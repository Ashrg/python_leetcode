"""Read-only BasePolicy contract that every AI-generated policy must implement."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Tuple


class BasePolicy(ABC):
    """Minimal contract between the read-only harness and AI-evolved policy code."""

    def __init__(self, **kwargs: Any) -> None:
        self.config: Dict[str, Any] = dict(kwargs)
        self.reset()

    @abstractmethod
    def reset(self) -> None:
        """Reset per-episode internal memory (called before every new fish seed)."""

    @abstractmethod
    def act(self, obs: Dict[str, float]) -> Tuple[float, float]:
        """Map current sensor dict `obs` -> `(reel_force in [0,1], rod_yaw in [-1,1])`."""
