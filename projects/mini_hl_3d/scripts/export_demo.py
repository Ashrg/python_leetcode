"""Export pre-recorded 3D physics replays for the static GitHub Pages showcase (docs/)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness import evaluate_policy, load_policy_from_file  # noqa: E402


def _compact_val(v):
    if isinstance(v, float):
        return round(v, 3)
    if isinstance(v, list):
        return [_compact_val(x) for x in v]
    if isinstance(v, dict):
        return {k: _compact_val(val) for k, val in v.items()}
    return v


def _compact_frame(f: dict) -> dict:
    """Round floats to 3 decimals to keep static JS bundle fast to load."""
    return {k: _compact_val(v) for k, v in f.items()}


def main() -> None:
    specs = [
        {
            "id": "trial0",
            "name": "Trial #0 Baseline",
            "subtitle": "Fixed medium reel (0.45) · No feedback",
            "path": ROOT / "results" / "snapshots" / "trial_000_221ad9ef71f7.py",
        },
        {
            "id": "deepseek",
            "name": "DeepSeek V4.1 Flash",
            "subtitle": "300-ep Blind HL · Stateless 38-line policy",
            "path": ROOT / "benchmarks" / "deepseek_v41_flash.py",
        },
        {
            "id": "antigravity",
            "name": "Antigravity Trial #15",
            "subtitle": "300-ep Blind HL · Feedforward 24-line champion",
            "path": ROOT / "benchmarks" / "antigravity_trial15.py",
        },
    ]

    strategies = []
    for spec in specs:
        policy, metrics = load_policy_from_file(spec["path"])
        code = spec["path"].read_text(encoding="utf-8")
        dev_summary = evaluate_policy(policy, "dev")
        holdout_summary = evaluate_policy(policy, "holdout", allow_holdout=True)

        replays = {}
        seed_meta = []
        for seed in range(10):
            rec = evaluate_policy(policy, "dev", record_seed=seed)
            ep = next(e for e in rec["episodes"] if e["seed"] == seed)
            frames = [_compact_frame(f) for f in rec["recorded_frames"]]
            replays[str(seed)] = frames
            seed_meta.append({
                "seed": seed,
                "species": frames[0].get("species", "FISH") if frames else "FISH",
                "outcome": ep["outcome"],
                "score": round(ep["score"], 1),
                "steps": ep["steps"],
            })

        strategies.append({
            "id": spec["id"],
            "name": spec["name"],
            "subtitle": spec["subtitle"],
            "ast_nodes": metrics.ast_nodes,
            "branches": metrics.branches,
            "code_lines": sum(1 for ln in code.splitlines() if ln.strip()),
            "dev_score": round(dev_summary["mean_score"], 2),
            "dev_landed": dev_summary["outcomes"]["landed"],
            "dev_outcomes": dev_summary["outcomes"],
            "holdout_score": round(holdout_summary["mean_score"], 2),
            "holdout_landed": holdout_summary["outcomes"]["landed"],
            "holdout_outcomes": holdout_summary["outcomes"],
            "diagnosis": dev_summary["diagnosis"],
            "code": code,
            "seeds": seed_meta,
            "replays": replays,
        })

    docs_dir = ROOT / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    out_js = docs_dir / "demo_data.js"
    payload = {"version": "v2-pro-fixed", "strategies": strategies}
    out_js.write_text(
        "window.__MINI_HL_DEMO__ = " + json.dumps(payload, separators=(",", ":")) + ";\n",
        encoding="utf-8",
    )
    size_kb = out_js.stat().st_size / 1024
    print(f"Exported {out_js} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
