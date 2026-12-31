"""Trial 0 Baseline Policy (AI-Writable Workspace, v2 Pro 4-Axis).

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
