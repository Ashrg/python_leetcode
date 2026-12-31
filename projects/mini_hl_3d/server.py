"""Zero-dependency HTTP server bridging Python physics/HL ledger with Three.js UI.

Usage:
    python3 server.py [--port 8765]
"""

from __future__ import annotations

import argparse
import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, urlparse

from harness import TrialLedger, evaluate_policy, load_policy_from_file
from orchestrator import (
    DEFAULT_EPISODE_BUDGET,
    archive_and_reset_workspace,
    count_episodes_used,
    next_required_mode,
    run_holdout_audit,
    run_single_evolution_step,
)

ROOT_DIR = Path(__file__).resolve().parent
WEB_DIR = ROOT_DIR / "web"

STATE_LOCK = threading.Lock()
LEDGER = TrialLedger(ROOT_DIR)
LAST_DIAGNOSIS: str = ""
EVOLUTION_STATUS: Dict[str, Any] = {
    "running": False,
    "episode_budget": DEFAULT_EPISODE_BUDGET,
    "episodes_used": 0,
    "next_mode": "iterate",
    "last_message": "Ready (Trial 0 baseline loaded).",
}


def reload_ledger_unlocked() -> TrialLedger:
    """Reload trials.jsonl from disk so external CLI / Subagent runs appear live in 3D UI!"""
    global LEDGER
    LEDGER = TrialLedger(ROOT_DIR)
    EVOLUTION_STATUS["episodes_used"] = count_episodes_used(LEDGER)
    EVOLUTION_STATUS["next_mode"] = next_required_mode(
        LEDGER, int(EVOLUTION_STATUS.get("episode_budget", DEFAULT_EPISODE_BUDGET))
    )
    return LEDGER


def ensure_baseline_recorded() -> None:
    """Ensure Trial 0 baseline is evaluated and recorded on first startup."""
    global LAST_DIAGNOSIS
    with STATE_LOCK:
        reload_ledger_unlocked()
        pol, metrics = load_policy_from_file(LEDGER.policy_path)
        res = evaluate_policy(pol, split="dev")
        LAST_DIAGNOSIS = res["diagnosis"]
        if not LEDGER.trials:
            LEDGER.judge_and_record(
                mode="baseline",
                hypothesis="Human intuition baseline: constant moderate pull (reel=0.45, yaw=0.0)",
                eval_result=res,
                metrics=metrics,
            )
        reload_ledger_unlocked()


def build_state_payload() -> Dict[str, Any]:
    with STATE_LOCK:
        reload_ledger_unlocked()
        best_path = LEDGER.best_policy_path if LEDGER.best_policy_path.exists() else LEDGER.policy_path
        best_code = best_path.read_text(encoding="utf-8")
        holdout_file = LEDGER.results_dir / "holdout_audit.json"
        holdout_audit = (
            json.loads(holdout_file.read_text(encoding="utf-8"))
            if holdout_file.exists()
            else None
        )
        return {
            "trials": LEDGER.trials,
            "best_trial_id": LEDGER.best_trial_id,
            "best_score": None if LEDGER.best_trial_id < 0 else round(LEDGER.best_score, 3),
            "best_code": best_code,
            "last_diagnosis": LAST_DIAGNOSIS,
            "holdout_audit": holdout_audit,
            "status": EVOLUTION_STATUS,
        }


def build_replay_payload(trial_id: Optional[int], seed: int) -> Dict[str, Any]:
    with STATE_LOCK:
        reload_ledger_unlocked()
        if not LEDGER.trials:
            target_path = LEDGER.policy_path
            trial_meta = None
        else:
            if trial_id is None or trial_id < 0 or trial_id >= len(LEDGER.trials):
                trial_id = LEDGER.best_trial_id if LEDGER.best_trial_id >= 0 else 0
            trial_meta = LEDGER.trials[trial_id]
            snap = LEDGER.snapshots_dir / trial_meta["snapshot"]
            target_path = snap if snap.exists() else LEDGER.policy_path

        code_text = target_path.read_text(encoding="utf-8")
        policy, _ = load_policy_from_file(target_path)

    res = evaluate_policy(policy, split="dev", record_seed=seed)
    ep_summary = next((ep for ep in res["episodes"] if ep["seed"] == seed), res["episodes"][0])
    return {
        "trial_id": trial_id,
        "trial_meta": trial_meta,
        "seed": seed,
        "code": code_text,
        "episode": ep_summary,
        "frames": res["recorded_frames"],
        "diagnosis": res["diagnosis"],
    }


class MiniHLRequestHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        print("[HTTP]", fmt % args, flush=True)

    def _send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def _send_json(self, data: Dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._send_cors_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            if path in ("/", "/index.html"):
                html_text = (WEB_DIR / "index.html").read_text(encoding="utf-8")
                # Inline three.min.js + boot payload so even sandboxed IDE webviews
                # that only fetch `GET /` render the full 3D scene & ledger in 0ms!
                three_path = WEB_DIR / "three.min.js"
                if three_path.exists():
                    three_js = three_path.read_text(encoding="utf-8")
                    # Escape any accidental </script in minified bundle
                    three_js_safe = three_js.replace("</script", "<\\/script")
                    boot_json = json.dumps(
                        {
                            "state": build_state_payload(),
                            "replay": build_replay_payload(None, 0),
                        },
                        ensure_ascii=False,
                    ).replace("</script", "<\\/script")
                    inline_block = (
                        f"<script>{three_js_safe}</script>\n"
                        f"<script>window.__MINI_HL_BOOT__ = {boot_json};</script>"
                    )
                    html_text = html_text.replace('<script src="three.min.js"></script>', inline_block, 1)

                html_bytes = html_text.encode("utf-8")
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(html_bytes)
                return

            if path == "/three.min.js" and (WEB_DIR / "three.min.js").exists():
                js_bytes = (WEB_DIR / "three.min.js").read_bytes()
                self.send_response(200)
                self._send_cors_headers()
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Content-Length", str(len(js_bytes)))
                self.send_header("Cache-Control", "public, max-age=86400")
                self.end_headers()
                self.wfile.write(js_bytes)
                return

            if path == "/api/state":
                self._send_json(build_state_payload())
                return

            if path == "/api/replay":
                qs = parse_qs(parsed.query)
                seed = int(qs.get("seed", ["0"])[0])
                seed = max(0, min(9, seed))
                tid_raw = qs.get("trial_id", [None])[0]
                tid = int(tid_raw) if tid_raw not in (None, "", "best") else None
                self._send_json(build_replay_payload(tid, seed))
                return

            self._send_json({"error": f"Not found: {path}"}, status=404)
        except Exception as exc:
            traceback.print_exc()
            self._send_json({"error": str(exc)}, status=500)

    def do_POST(self) -> None:
        global LAST_DIAGNOSIS
        parsed = urlparse(self.path)
        content_len = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(content_len).decode("utf-8")) if content_len > 0 else {}

        try:
            if parsed.path == "/api/evolve_step":
                with STATE_LOCK:
                    reload_ledger_unlocked()
                budget = int(body.get("episode_budget", EVOLUTION_STATUS.get("episode_budget", DEFAULT_EPISODE_BUDGET)))
                EVOLUTION_STATUS["episode_budget"] = budget
                out = run_single_evolution_step(
                    ledger=LEDGER,
                    state_lock=STATE_LOCK,
                    evolution_status=EVOLUTION_STATUS,
                    mode_override=body.get("mode"),
                    model=str(body.get("model", "deepseek-chat")),
                    api_key=body.get("api_key"),
                    base_url=body.get("base_url"),
                    episode_budget=budget,
                )
                if out.get("diagnosis"):
                    LAST_DIAGNOSIS = out["diagnosis"]
                self._send_json(out)
                return

            if parsed.path == "/api/holdout_audit":
                with STATE_LOCK:
                    reload_ledger_unlocked()
                    out = run_holdout_audit(LEDGER)
                    EVOLUTION_STATUS["last_message"] = out["message"]
                self._send_json(out)
                return

            if parsed.path == "/api/reset":
                with STATE_LOCK:
                    out = archive_and_reset_workspace(tag=str(body.get("tag", "run")))
                    reload_ledger_unlocked()
                    EVOLUTION_STATUS["last_message"] = out["message"]
                self._send_json(out)
                return

            self._send_json({"error": "Unknown POST endpoint"}, status=404)
        except Exception as exc:
            traceback.print_exc()
            EVOLUTION_STATUS["running"] = False
            EVOLUTION_STATUS["last_message"] = f"执行异常: {exc}"
            self._send_json({"ok": False, "message": str(exc)}, status=500)


def main() -> None:
    parser = argparse.ArgumentParser(description="Mini-HL 3D Fishing Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    ensure_baseline_recorded()
    server = ThreadingHTTPServer((args.host, args.port), MiniHLRequestHandler)
    print(f"[Mini-HL 3D] Cockpit running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Mini-HL 3D] Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
