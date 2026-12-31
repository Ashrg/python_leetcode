"""Deterministic Split Evaluator & Pro Failure Trajectory Summarizer (v2 Pro).

Enforces core Heuristic Learning anti-cheating invariants:
1. Fixed deterministic seeds per split (`dev` = 10 fish across all 4 species;
   `holdout` = 20 locked exam fish).
2. Strict `holdout` lock: optimization loops may ONLY evaluate `split="dev"`.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import numpy as np

from .fishing_env import Fishing3DEnv

DEV_SEEDS: List[int] = list(range(0, 10))          # 10 diverse training fish
HOLDOUT_SEEDS: List[int] = list(range(1000, 1020))  # 20 locked exam fish


def evaluate_policy(
    policy: Any,
    split: str = "dev",
    allow_holdout: bool = False,
    record_seed: Optional[int] = None,
) -> Dict[str, Any]:
    """Run policy across all seeds in `split` and return metrics + failure diagnosis."""
    if split == "dev":
        seeds = DEV_SEEDS
    elif split == "holdout":
        if not allow_holdout:
            raise PermissionError(
                "Holdout split is LOCKED during iterative optimization! "
                "Only final audit may pass allow_holdout=True."
            )
        seeds = HOLDOUT_SEEDS
    else:
        raise ValueError(f"Unknown split: {split!r}. Expected 'dev' or 'holdout'.")

    env = Fishing3DEnv()
    episode_results: List[Dict[str, Any]] = []
    total_steps = 0
    outcomes: Dict[str, int] = {
        "landed": 0,
        "line_break": 0,
        "snagged_reef": 0,
        "hook_thrown": 0,
        "spooled": 0,
        "timeout": 0,
    }
    recorded_frames: List[Dict[str, Any]] = []

    for seed in seeds:
        obs = env.reset(seed=seed)
        if hasattr(policy, "reset"):
            policy.reset()

        ep_reward = 0.0
        tail_trace: List[str] = []
        should_record = record_seed == seed
        if should_record:
            init_frame = env.export_render_frame()
            init_frame["reel_force"] = 0.0
            init_frame["outcome"] = "running"
            init_frame["reward"] = 0.0
            recorded_frames.append(init_frame)

        done = False
        info: Dict[str, Any] = {}
        while not done:
            action = policy.act(obs)
            obs, reward, done, info = env.step(action)
            ep_reward += reward
            total_steps += 1

            if should_record:
                frame = env.export_render_frame()
                frame["reel_force"] = info["reel_force"]
                frame["outcome"] = info["outcome"]
                frame["reward"] = round(ep_reward, 2)
                recorded_frames.append(frame)

            # Rolling 10-frame post-mortem trace (ONLY observable fields + actions!)
            trace_line = (
                f"t={int(obs['step']):03d} | pos=({obs['fish_x']:+.1f},{obs['fish_y']:+.2f},{obs['fish_z']:.1f}) "
                f"reef=[{obs['reef_left_x']:.1f},{obs['reef_right_x']:.1f}] L={obs['line_length']:.1f} "
                f"T={obs['tension']:.2f} slip={obs['drag_slip_rate']:.1f} ang={obs['rod_line_angle']:.0f}deg -> "
                f"act=(reel={info['reel_force']:.2f}, drag={info['drag_setting']:.2f}, "
                f"yaw={info['rod_yaw']:+.2f}, pitch={info['rod_pitch']:+.2f})"
            )
            tail_trace.append(trace_line)
            if len(tail_trace) > 10:
                tail_trace.pop(0)

        outcome = info.get("outcome", "timeout")
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        episode_results.append(
            {
                "seed": seed,
                "score": round(ep_reward, 3),
                "steps": int(obs["step"]),
                "outcome": outcome,
                "final_dist": info.get("shore_dist", 0.0),
                "final_tension": info.get("tension", 0.0),
                "tail_trace": tail_trace,
            }
        )

    scores = [ep["score"] for ep in episode_results]
    mean_score = float(np.mean(scores))
    land_rate = outcomes["landed"] / len(seeds)
    diagnosis = _build_trajectory_diagnosis(split, episode_results, outcomes, mean_score)

    return {
        "split": split,
        "num_episodes": len(seeds),
        "mean_score": round(mean_score, 3),
        "min_score": round(float(np.min(scores)), 3),
        "max_score": round(float(np.max(scores)), 3),
        "land_rate": round(land_rate, 3),
        "outcomes": outcomes,
        "total_steps": total_steps,
        "episodes": episode_results,
        "diagnosis": diagnosis,
        "recorded_frames": recorded_frames,
    }


def _build_trajectory_diagnosis(
    split: str,
    episodes: List[Dict[str, Any]],
    outcomes: Dict[str, int],
    mean_score: float,
) -> str:
    """Condense rollouts into a rich, strictly black-box failure report for the Coding Agent."""
    n = len(episodes)
    lines = [
        f"=== Evaluation Summary ({split.upper()}, {n} fish) ===",
        f"Mean Score: {mean_score:.2f} | Landed: {outcomes['landed']}/{n} | "
        f"LineBreak: {outcomes['line_break']}/{n} | SnaggedReef: {outcomes['snagged_reef']}/{n} | "
        f"HookThrown: {outcomes['hook_thrown']}/{n} | Spooled: {outcomes['spooled']}/{n} | "
        f"Timeout: {outcomes['timeout']}/{n}",
    ]

    failures = [ep for ep in episodes if ep["outcome"] != "landed"]
    failures.sort(key=lambda e: e["score"])

    if not failures:
        fastest = min(episodes, key=lambda e: e["steps"])
        slowest = max(episodes, key=lambda e: e["steps"])
        lines.append(
            f"All {n} fish landed! Fastest={fastest['steps']} steps (seed {fastest['seed']}), "
            f"Slowest={slowest['steps']} steps (seed {slowest['seed']}). "
            "Focus on faster pumping, tighter reef avoidance, or simplifying code structure."
        )
        return "\n".join(lines)

    lines.append("\n--- Worst 3 Failure Post-Mortems (Last 10 frames before failure) ---")
    for fail in failures[:3]:
        lines.append(
            f"[Seed {fail['seed']}] Outcome={fail['outcome'].upper()} at step {fail['steps']} "
            f"(score={fail['score']:.2f}, final_dist={fail['final_dist']:.2f}m, "
            f"final_tension={fail['final_tension']:.2f}):"
        )
        for t_line in fail["tail_trace"]:
            lines.append(f"  {t_line}")

    return "\n".join(lines)
