"""AST Complexity Gate, Sandbox Static Checker, and Append-Only Trial Ledger."""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import shutil
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

ALLOWED_IMPORTS: Set[str] = {
    "math",
    "numpy",
    "np",
    "typing",
    "collections",
    "dataclasses",
    "__future__",
}

FORBIDDEN_CALLS: Set[str] = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "globals",
    "locals",
    "getattr",
    "setattr",
}

MAX_AST_NODES: int = 460
MAX_BRANCHES: int = 26


@dataclass
class CodeMetrics:
    valid: bool
    error: str
    loc: int
    ast_nodes: int
    branches: int
    code_hash: str


def inspect_policy_code(source: str) -> CodeMetrics:
    """Statically verify sandbox safety and measure true AST structural complexity."""
    code_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]
    loc = sum(
        1
        for line in source.splitlines()
        if line.strip() and not line.strip().startswith("#")
    )

    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return CodeMetrics(False, f"SyntaxError: {exc}", loc, 0, 0, code_hash)

    ast_nodes = 0
    branches = 0

    for node in ast.walk(tree):
        ast_nodes += 1

        # 1. Check imports whitelist (blocks `import harness`, `import os`, etc.)
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_pkg = alias.name.split(".")[0]
                if root_pkg not in ALLOWED_IMPORTS:
                    return CodeMetrics(
                        False,
                        f"Forbidden import '{alias.name}'. Allowed: {sorted(ALLOWED_IMPORTS)}",
                        loc,
                        ast_nodes,
                        branches,
                        code_hash,
                    )
        elif isinstance(node, ast.ImportFrom):
            root_pkg = (node.module or "").split(".")[0]
            if node.level > 0 or root_pkg not in ALLOWED_IMPORTS:
                return CodeMetrics(
                    False,
                    f"Forbidden import from '{node.module}'. Allowed: {sorted(ALLOWED_IMPORTS)}",
                    loc,
                    ast_nodes,
                    branches,
                    code_hash,
                )

        # 2. Check forbidden builtin calls (`open`, `eval`, `getattr`, etc.)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                return CodeMetrics(
                    False,
                    f"Forbidden builtin call '{node.func.id}()' in policy sandbox.",
                    loc,
                    ast_nodes,
                    branches,
                    code_hash,
                )

        # 3. Count control-flow branching complexity (immune to 1-line cramming tricks!)
        elif isinstance(
            node,
            (ast.If, ast.IfExp, ast.For, ast.While, ast.Try, ast.BoolOp),
        ):
            branches += 1

    return CodeMetrics(True, "", loc, ast_nodes, branches, code_hash)


def load_policy_from_file(policy_path: Path) -> Tuple[Any, CodeMetrics]:
    """Validate and dynamically load `FishingPolicy` from `policy_workspace/policy.py`."""
    source = policy_path.read_text(encoding="utf-8")
    metrics = inspect_policy_code(source)
    if not metrics.valid:
        raise ValueError(f"Policy failed sandbox check: {metrics.error}")

    spec = importlib.util.spec_from_file_location("evolved_fishing_policy", str(policy_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot create module spec from {policy_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    policy_cls = getattr(module, "FishingPolicy", None)
    if policy_cls is None:
        raise ValueError("`policy.py` must define a `class FishingPolicy`.")

    instance = policy_cls()
    if not callable(getattr(instance, "reset", None)) or not callable(
        getattr(instance, "act", None)
    ):
        raise ValueError("`FishingPolicy` must implement `reset(self)` and `act(self, obs)`.")

    return instance, metrics


class TrialLedger:
    """Append-only experiment ledger with AST bloat gating and automatic rollback."""

    def __init__(self, workspace_root: Path) -> None:
        self.root = workspace_root
        self.policy_path = self.root / "policy_workspace" / "policy.py"
        self.results_dir = self.root / "results"
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.ledger_path = self.results_dir / "trials.jsonl"
        self.best_policy_path = self.results_dir / "best_policy.py"
        self.snapshots_dir = self.results_dir / "snapshots"
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

        self.best_score: float = float("-inf")
        self.best_metrics: Optional[CodeMetrics] = None
        self.best_trial_id: int = -1
        self.trials: List[Dict[str, Any]] = []
        self._load_existing()

    def _load_existing(self) -> None:
        if not self.ledger_path.exists():
            return
        for line in self.ledger_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            self.trials.append(rec)
            if rec.get("accepted"):
                self.best_score = float(rec["mean_score"])
                self.best_trial_id = int(rec["trial_id"])
                self.best_metrics = CodeMetrics(
                    valid=True,
                    error="",
                    loc=int(rec["loc"]),
                    ast_nodes=int(rec["ast_nodes"]),
                    branches=int(rec["branches"]),
                    code_hash=str(rec["code_hash"]),
                )

    def judge_and_record(
        self,
        mode: str,
        hypothesis: str,
        eval_result: Dict[str, Any],
        metrics: CodeMetrics,
        min_improve: float = 1.0,
        simplify_tol: float = 1.5,
    ) -> Dict[str, Any]:
        """Decide whether to accept or rollback the current candidate policy."""
        trial_id = len(self.trials)
        score = float(eval_result["mean_score"])
        accepted = False
        reason = ""

        # Hard AST ceiling check (anti-spaghetti gate)
        if metrics.ast_nodes > MAX_AST_NODES or metrics.branches > MAX_BRANCHES:
            accepted = False
            reason = (
                f"Rejected by AST Bloat Gate: nodes={metrics.ast_nodes}/{MAX_AST_NODES}, "
                f"branches={metrics.branches}/{MAX_BRANCHES}."
            )
        elif mode == "baseline" or self.best_metrics is None:
            accepted = True
            reason = f"Initial baseline established (score={score:.2f})."
        elif mode == "simplify":
            prev_nodes = self.best_metrics.ast_nodes
            if score >= self.best_score - simplify_tol and metrics.ast_nodes < prev_nodes:
                accepted = True
                reason = (
                    f"Simplification accepted! AST nodes {prev_nodes} -> {metrics.ast_nodes} "
                    f"while maintaining score ({score:.2f} vs best {self.best_score:.2f})."
                )
            else:
                accepted = False
                reason = (
                    f"Simplification rejected: score={score:.2f} (min {self.best_score - simplify_tol:.2f}), "
                    f"AST nodes={metrics.ast_nodes} (must be < {prev_nodes})."
                )
        else:  # mode == "iterate"
            gain = score - self.best_score
            prev_nodes = self.best_metrics.ast_nodes
            node_growth = metrics.ast_nodes - prev_nodes
            # Reject trivial score gain if code bloated dramatically
            if gain >= min_improve:
                if gain < 3.0 and node_growth > 80:
                    accepted = False
                    reason = (
                        f"Rejected marginal gain (+{gain:.2f}) with heavy code bloat "
                        f"(+{node_growth} AST nodes)."
                    )
                else:
                    accepted = True
                    reason = f"New best score! {self.best_score:.2f} -> {score:.2f} (+{gain:.2f})."
            else:
                accepted = False
                reason = (
                    f"Score did not beat best ({score:.2f} vs best {self.best_score:.2f}, "
                    f"delta={gain:+.2f} < +{min_improve:.2f})."
                )

        # Save candidate snapshot for history replay
        snap_file = self.snapshots_dir / f"trial_{trial_id:03d}_{metrics.code_hash}.py"
        shutil.copy2(self.policy_path, snap_file)

        if accepted:
            if score > self.best_score or mode in ("baseline", "simplify"):
                self.best_score = max(self.best_score, score) if mode != "baseline" else score
                if mode == "simplify" and score > self.best_score:
                    self.best_score = score
            self.best_metrics = metrics
            self.best_trial_id = trial_id
            shutil.copy2(self.policy_path, self.best_policy_path)
        else:
            self.rollback_to_best()

        record = {
            "trial_id": trial_id,
            "mode": mode,
            "accepted": accepted,
            "reason": reason,
            "hypothesis": hypothesis,
            "mean_score": round(score, 3),
            "land_rate": eval_result["land_rate"],
            "num_episodes": int(eval_result["num_episodes"]),
            "outcomes": eval_result["outcomes"],
            "total_steps": eval_result["total_steps"],
            "best_score_so_far": round(self.best_score, 3),
            **asdict(metrics),
            "snapshot": str(snap_file.name),
        }
        self.trials.append(record)
        with self.ledger_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

        return record

    def rollback_to_best(self) -> None:
        """Restore `policy_workspace/policy.py` from `results/best_policy.py`."""
        if self.best_policy_path.exists():
            shutil.copy2(self.best_policy_path, self.policy_path)
