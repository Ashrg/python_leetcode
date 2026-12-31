"""Mini-HL 3D Evolution Orchestrator (CLI + DeepSeek API + Subagent Gatekeeper).

Core Invariants:
1. Hard Fishing Episode Budget (`EPISODE_BUDGET = 100` fish = 10 rounds x 10 dev fish).
   Optimization stops strictly once `episodes_used >= EPISODE_BUDGET`.
2. Mandatory Simplification Gate & Auto-Rollback:
   Whenever an `iterate` round sets a new `best_score` (and `ast_nodes > 85`), the very
   next round is FORCED into `simplify` mode. Any failed `iterate` or `simplify` round
   is automatically rolled back to `results/best_policy.py`.
3. Dual Execution Modes:
   - Cloud LLM API (`deepseek-chat` / `deepseek-reasoner` via OpenAI-compatible SDK)
   - Controlled CLI (`status`, `evaluate`, `audit-holdout`, `reset`) for blind Subagents.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from harness import (
    DEV_SEEDS,
    CodeMetrics,
    TrialLedger,
    evaluate_policy,
    inspect_policy_code,
    load_policy_from_file,
)
from harness.ledger import MAX_AST_NODES, MAX_BRANCHES

ROOT_DIR = Path(__file__).resolve().parent
PROMPTS_DIR = ROOT_DIR / "prompts"
DEFAULT_EPISODE_BUDGET: int = 300  # 30 rounds x 10 dev fish

BASELINE_POLICY_SOURCE = '''"""Trial 0 Baseline Policy (AI-Writable Workspace, v2 Pro 4-Axis).

Human-provided naive baseline: moderate reel crank (0.45), fixed star-drag clutch (0.65),
centered rod yaw (0.0), and standard medium-high rod pitch (0.30).
The Coding Agent will iteratively evolve this file based on trajectory diagnostics.
"""

from typing import Dict, Tuple


class FishingPolicy:
    """Evolving 4-axis 3D pro fishing controller."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        """Reset per-episode state before fighting a new fish."""
        pass

    def act(self, obs: Dict[str, float]) -> Tuple[float, float, float, float]:
        """Return (reel_force [0,1], drag_setting [0,1], rod_yaw [-1,1], rod_pitch [-1,1])."""
        return (0.45, 0.65, 0.0, 0.30)
'''


def load_dotenv_vars() -> Dict[str, str]:
    """Lightweight .env reader (no external python-dotenv dependency required)."""
    env_map: Dict[str, str] = {}
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env_map[k.strip()] = v.strip().strip('"').strip("'")
    return env_map


def count_episodes_used(ledger: TrialLedger) -> int:
    """Count total fishing episodes consumed across all recorded dev trials."""
    total = 0
    for t in ledger.trials:
        if "num_episodes" in t:
            total += int(t["num_episodes"])
        elif "outcomes" in t:
            total += sum(int(v) for v in t["outcomes"].values())
    return total


def next_required_mode(ledger: TrialLedger, episode_budget: int = DEFAULT_EPISODE_BUDGET) -> str:
    """Determine next state: 'baseline' | 'iterate' | 'simplify' | 'budget_exhausted'."""
    if not ledger.trials:
        return "baseline"
    if count_episodes_used(ledger) >= episode_budget:
        return "budget_exhausted"

    last = ledger.trials[-1]
    # Mandatory Simplification Gate right after every new best iterate round!
    if last.get("mode") == "iterate" and last.get("accepted"):
        return "simplify"
    return "iterate"


def format_trial_history(ledger: TrialLedger, max_rows: int = 10) -> str:
    if not ledger.trials:
        return "(No previous trials yet.)"
    lines = []
    for t in ledger.trials[-max_rows:]:
        mark = "ACCEPTED" if t["accepted"] else "ROLLED_BACK"
        o = t.get("outcomes", {})
        landed = o.get("landed", 0)
        brk = o.get("line_break", 0)
        reef = o.get("snagged_reef", 0)
        hook = o.get("hook_thrown", o.get("escaped", 0))
        spl = o.get("spooled", 0)
        tout = o.get("timeout", 0)
        lines.append(
            f"- Trial #{t['trial_id']} [{t['mode'].upper()}] -> {mark} | "
            f"score={t['mean_score']:+.2f} (land={landed}/10, brk={brk}, reef={reef}, hook={hook}, spl={spl}, to={tout}) | "
            f"AST={t['ast_nodes']}, branches={t['branches']} | "
            f"Hypothesis: {t.get('hypothesis', '')} | Note: {t.get('reason', '')}"
        )
    return "\n".join(lines)


def get_best_diagnosis(ledger: TrialLedger) -> str:
    best_path = ledger.best_policy_path if ledger.best_policy_path.exists() else ledger.policy_path
    pol, _ = load_policy_from_file(best_path)
    res = evaluate_policy(pol, split="dev")
    return str(res["diagnosis"])


def build_prompt_for_llm(
    ledger: TrialLedger,
    mode: str,
    last_diagnosis: str,
    episode_budget: int = DEFAULT_EPISODE_BUDGET,
) -> str:
    best_path = ledger.best_policy_path if ledger.best_policy_path.exists() else ledger.policy_path
    best_code = best_path.read_text(encoding="utf-8")
    best_metrics = ledger.best_metrics or inspect_policy_code(best_code)
    episodes_used = count_episodes_used(ledger)

    template_file = PROMPTS_DIR / ("simplify.md" if mode == "simplify" else "iterate.md")
    text = template_file.read_text(encoding="utf-8")

    replacements = {
        "{{EPISODE_BUDGET}}": str(episode_budget),
        "{{EPISODES_USED}}": str(episodes_used),
        "{{MAX_AST_NODES}}": str(MAX_AST_NODES),
        "{{MAX_BRANCHES}}": str(MAX_BRANCHES),
        "{{TRIAL_HISTORY}}": format_trial_history(ledger),
        "{{BEST_SCORE}}": f"{ledger.best_score:+.2f}",
        "{{MIN_ACCEPT_SCORE}}": f"{ledger.best_score - 1.5:+.2f}",
        "{{CURRENT_AST_NODES}}": str(best_metrics.ast_nodes),
        "{{CURRENT_BRANCHES}}": str(best_metrics.branches),
        "{{CURRENT_LOC}}": str(best_metrics.loc),
        "{{CURRENT_BEST_CODE}}": best_code.strip(),
        "{{LAST_DIAGNOSIS}}": last_diagnosis.strip(),
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text


def parse_llm_response(raw_text: str) -> Tuple[str, str]:
    """Extract `HYPOTHESIS:` line and Python code block from LLM output."""
    hyp = "LLM proposed controller refinement"
    for line in raw_text.splitlines():
        clean = line.strip().lstrip("*#>- ")
        if clean.upper().startswith("HYPOTHESIS:"):
            hyp = clean.split(":", 1)[1].strip().strip("*")
            break

    code_blocks = re.findall(r"```(?:python)?\s*\n([\s\S]*?)```", raw_text, flags=re.IGNORECASE)
    if not code_blocks:
        raise ValueError("LLM response did not contain a ```python ... ``` code block.")
    # Pick the block defining FishingPolicy if multiple exist
    chosen = next((b for b in code_blocks if "class FishingPolicy" in b), code_blocks[-1])
    return hyp, chosen.strip() + "\n"


def evaluate_current_candidate(
    ledger: TrialLedger,
    hypothesis: str,
    episode_budget: int = DEFAULT_EPISODE_BUDGET,
    mode_override: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate, benchmark on 10 dev fish, enforce simplify/rollback gate, and log trial."""
    req_mode = next_required_mode(ledger, episode_budget)
    if req_mode == "budget_exhausted":
        return {
            "ok": False,
            "budget_exhausted": True,
            "episodes_used": count_episodes_used(ledger),
            "episode_budget": episode_budget,
            "message": f"钓鱼预算已满 ({count_episodes_used(ledger)}/{episode_budget} 竿)！请执行 Holdout 终考验收。",
        }

    mode = mode_override if mode_override in ("baseline", "iterate", "simplify") else req_mode

    # 1. Static AST & runtime loading check (auto-rollback on syntax/sandbox violation!)
    source = ledger.policy_path.read_text(encoding="utf-8")
    metrics = inspect_policy_code(source)
    if not metrics.valid:
        ledger.rollback_to_best()
        return {
            "ok": False,
            "accepted": False,
            "mode": mode,
            "episodes_used": count_episodes_used(ledger),
            "episode_budget": episode_budget,
            "message": f"AST 沙箱拦截并已自动回退: {metrics.error}",
        }

    try:
        policy, metrics = load_policy_from_file(ledger.policy_path)
        eval_res = evaluate_policy(policy, split="dev")
    except Exception as exc:
        # Runtime crash during fishing rollout still touched the env -> rollback safely!
        ledger.rollback_to_best()
        return {
            "ok": False,
            "accepted": False,
            "mode": mode,
            "episodes_used": count_episodes_used(ledger),
            "episode_budget": episode_budget,
            "message": f"策略运行报错并已自动回退至最优版本: {exc}",
        }

    # 2. Ledger judgment (handles simplify gate, bloat check, and automatic rollback)
    record = ledger.judge_and_record(
        mode=mode,
        hypothesis=hypothesis,
        eval_result=eval_res,
        metrics=metrics,
    )

    used = count_episodes_used(ledger)
    next_mode = next_required_mode(ledger, episode_budget)
    best_diag = eval_res["diagnosis"] if record["accepted"] else get_best_diagnosis(ledger)

    action_tag = "✅ 采纳更新" if record["accepted"] else "↩️ 自动回退"
    msg = (
        f"Trial #{record['trial_id']} [{mode.upper()}] {action_tag}: "
        f"得分 {record['mean_score']:+.2f} (上岸 {record['outcomes']['landed']}/10, AST={record['ast_nodes']}) | "
        f"{record['reason']} | 预算: {used}/{episode_budget} 竿 (下一轮: {next_mode.upper()})"
    )
    return {
        "ok": True,
        "accepted": record["accepted"],
        "mode": mode,
        "next_mode": next_mode,
        "trial": record,
        "episodes_used": used,
        "episode_budget": episode_budget,
        "diagnosis": best_diag,
        "message": msg,
    }


def call_cloud_llm(
    prompt: str,
    model: str = "deepseek-chat",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
) -> str:
    """Call DeepSeek or OpenAI-compatible API to synthesize the next policy."""
    from openai import OpenAI

    dotenv = load_dotenv_vars()
    resolved_key = (
        (api_key or "").strip()
        or dotenv.get("DEEPSEEK_API_KEY")
        or os.environ.get("DEEPSEEK_API_KEY")
        or dotenv.get("OPENAI_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or ""
    )
    if not resolved_key:
        raise RuntimeError(
            "未检测到 API Key！请在网页输入框填入 DeepSeek API Key，或在 mini_hl_3d/.env 中配置 DEEPSEEK_API_KEY=sk-..."
        )

    resolved_url = (
        (base_url or "").strip()
        or dotenv.get("LLM_BASE_URL")
        or os.environ.get("LLM_BASE_URL")
        or ("https://api.deepseek.com" if "deepseek" in model.lower() else "https://api.openai.com/v1")
    )

    client = OpenAI(api_key=resolved_key, base_url=resolved_url, timeout=95.0)
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": "You are an expert control-systems Coding Agent performing Heuristic Learning. Output HYPOTHESIS: followed by one complete ```python code block.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.4,
    )
    content = resp.choices[0].message.content or ""
    return content


def run_single_evolution_step(
    ledger: TrialLedger,
    state_lock: Optional[threading.Lock] = None,
    evolution_status: Optional[Dict[str, Any]] = None,
    mode_override: Optional[str] = None,
    model: str = "deepseek-chat",
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    episode_budget: int = DEFAULT_EPISODE_BUDGET,
) -> Dict[str, Any]:
    """Run 1 complete LLM evolution round: Prompt -> LLM -> Write -> Eval -> Gate/Rollback."""
    lock = state_lock or threading.Lock()
    with lock:
        mode = mode_override or next_required_mode(ledger, episode_budget)
        if mode == "budget_exhausted":
            msg = f"固定钓鱼预算已用完 ({count_episodes_used(ledger)}/{episode_budget} 竿)，请点击 Holdout 终考验收！"
            if evolution_status is not None:
                evolution_status["last_message"] = msg
            return {"ok": False, "budget_exhausted": True, "message": msg}

        diag = get_best_diagnosis(ledger)
        prompt = build_prompt_for_llm(ledger, mode, diag, episode_budget=episode_budget)
        if evolution_status is not None:
            evolution_status["running"] = True
            evolution_status["last_message"] = f"正在请求 {model} 执行 [{mode.upper()}] 进化..."

    try:
        raw_reply = call_cloud_llm(prompt, model=model, api_key=api_key, base_url=base_url)
        hypothesis, new_code = parse_llm_response(raw_reply)

        with lock:
            ledger.policy_path.write_text(new_code, encoding="utf-8")
            out = evaluate_current_candidate(
                ledger,
                hypothesis=f"[{model}] {hypothesis}",
                episode_budget=episode_budget,
                mode_override=mode,
            )
            if evolution_status is not None:
                evolution_status["episodes_used"] = out.get("episodes_used", count_episodes_used(ledger))
                evolution_status["episode_budget"] = episode_budget
                evolution_status["next_mode"] = next_required_mode(ledger, episode_budget)
                evolution_status["last_message"] = out["message"]
            return out
    finally:
        if evolution_status is not None:
            evolution_status["running"] = False


def run_holdout_audit(ledger: TrialLedger) -> Dict[str, Any]:
    """Unlock the 20 unseen holdout fish (`seed 1000..1019`) for final exam audit!"""
    best_path = ledger.best_policy_path if ledger.best_policy_path.exists() else ledger.policy_path
    policy, metrics = load_policy_from_file(best_path)
    res = evaluate_policy(policy, split="holdout", allow_holdout=True)
    audit_record = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "best_trial_id": ledger.best_trial_id,
        "dev_best_score": round(ledger.best_score, 3),
        "holdout_mean_score": res["mean_score"],
        "holdout_land_rate": res["land_rate"],
        "holdout_outcomes": res["outcomes"],
        "ast_nodes": metrics.ast_nodes,
        "branches": metrics.branches,
        "loc": metrics.loc,
    }
    audit_path = ledger.results_dir / "holdout_audit.json"
    audit_path.write_text(json.dumps(audit_record, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "ok": True,
        "audit": audit_record,
        "diagnosis": res["diagnosis"],
        "message": (
            f"🏆 Holdout 终考 (20条陌生鱼): 均分 {res['mean_score']:+.2f} | "
            f"上岸 {res['outcomes']['landed']}/20 ({int(res['land_rate']*100)}%) | "
            f"(对比训练池 Best: {ledger.best_score:+.2f}, AST={metrics.ast_nodes})"
        ),
    }


def archive_and_reset_workspace(tag: str = "run") -> Dict[str, Any]:
    """Archive current `results/` and reset `policy.py` back to Trial 0 baseline for A/B comparison."""
    results_dir = ROOT_DIR / "results"
    ts = time.strftime("%Y%m%d_%H%M%S")
    archive_dir = ROOT_DIR / "archives" / f"{tag}_{ts}"
    if results_dir.exists() and (results_dir / "trials.jsonl").exists():
        archive_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(results_dir, archive_dir)
        shutil.rmtree(results_dir)

    policy_path = ROOT_DIR / "policy_workspace" / "policy.py"
    policy_path.write_text(BASELINE_POLICY_SOURCE, encoding="utf-8")
    fresh_ledger = TrialLedger(ROOT_DIR)
    pol, metrics = load_policy_from_file(policy_path)
    res = evaluate_policy(pol, split="dev")
    fresh_ledger.judge_and_record(
        mode="baseline",
        hypothesis="Human intuition baseline: constant moderate pull (reel=0.45, yaw=0.0)",
        eval_result=res,
        metrics=metrics,
    )
    return {
        "ok": True,
        "archived_to": str(archive_dir) if archive_dir.exists() else None,
        "message": f"已归档旧实验并重置回 Trial #0 基线 (已用 10/{DEFAULT_EPISODE_BUDGET} 竿)。",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini-HL 3D Evolution Orchestrator CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="Show budget, required mode, best code, and diagnosis")
    p_status.add_argument("--budget", type=int, default=DEFAULT_EPISODE_BUDGET)

    p_eval = sub.add_parser("evaluate", help="Evaluate candidate policy_workspace/policy.py")
    p_eval.add_argument("--hypothesis", required=True, help="1-sentence physical hypothesis")
    p_eval.add_argument("--budget", type=int, default=DEFAULT_EPISODE_BUDGET)

    p_llm = sub.add_parser("run-llm", help="Run N rounds with DeepSeek / OpenAI-compatible API")
    p_llm.add_argument("--steps", type=int, default=1)
    p_llm.add_argument("--model", default="deepseek-chat")
    p_llm.add_argument("--budget", type=int, default=DEFAULT_EPISODE_BUDGET)

    sub.add_parser("audit-holdout", help="Run locked 20-fish Holdout final exam")

    p_reset = sub.add_parser("reset", help="Archive current results and reset to Trial 0")
    p_reset.add_argument("--tag", default="experiment")

    args = parser.parse_args()
    ledger = TrialLedger(ROOT_DIR)
    if not ledger.trials:
        pol, m = load_policy_from_file(ledger.policy_path)
        res = evaluate_policy(pol, split="dev")
        ledger.judge_and_record("baseline", "Initial constant 0.45 baseline", res, m)

    if args.cmd == "status":
        used = count_episodes_used(ledger)
        req_mode = next_required_mode(ledger, args.budget)
        diag = get_best_diagnosis(ledger)
        prompt_preview = (
            "BUDGET EXHAUSTED — STOP OPTIMIZING!"
            if req_mode == "budget_exhausted"
            else build_prompt_for_llm(ledger, req_mode, diag, episode_budget=args.budget)
        )
        print(f"=== MINI-HL 3D STATUS ===")
        print(f"Fishing Budget: {used} / {args.budget} episodes used ({len(DEV_SEEDS)} fish per eval)")
        print(f"REQUIRED NEXT MODE: {req_mode.upper()}")
        print(f"Current Best Trial: #{ledger.best_trial_id} | Best Score: {ledger.best_score:+.2f}")
        print("\n" + prompt_preview)

    elif args.cmd == "evaluate":
        out = evaluate_current_candidate(ledger, hypothesis=args.hypothesis, episode_budget=args.budget)
        print(out["message"])
        if out.get("diagnosis"):
            print("\n" + out["diagnosis"])

    elif args.cmd == "run-llm":
        for i in range(args.steps):
            if next_required_mode(ledger, args.budget) == "budget_exhausted":
                print("Fishing episode budget reached. Stopping.")
                break
            out = run_single_evolution_step(ledger, model=args.model, episode_budget=args.budget)
            print(f"[Step {i+1}/{args.steps}] {out['message']}")

    elif args.cmd == "audit-holdout":
        out = run_holdout_audit(ledger)
        print(out["message"])
        print("\n" + out["diagnosis"])

    elif args.cmd == "reset":
        out = archive_and_reset_workspace(tag=args.tag)
        print(out["message"])


if __name__ == "__main__":
    main()
