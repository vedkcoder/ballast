"""Run limits. The loop calls Budget.check() before every step."""

from __future__ import annotations

import math
import time
from collections.abc import Callable

from harness.core.types import TerminationStatus

Clock = Callable[[], float]


def _check_limit(name: str, value: float | None) -> None:
    if value is not None and not (math.isfinite(value) and value > 0):
        raise ValueError(f"{name} must be a positive finite number, got {value}")


class Budget:
    """Limits and usage of one run.

    A limit is used up once usage reaches it: max_turns=3 allows three turns.
    None means unlimited. The wall clock starts when the budget is created.

    Args:
        max_turns: Most turns the run may take.
        step_timeout_s: Most seconds a single step may take. The budget only
            reports it through step_timeout(); the caller enforces it.
        wall_clock_s: Most seconds the whole run may take.
        max_tokens: Most tokens the run may use.
        max_cost_usd: Most the run may spend.
        clock: Returns seconds from a monotonic source.
    """

    def __init__(
        self,
        max_turns: int,
        *,
        step_timeout_s: float | None = None,
        wall_clock_s: float | None = None,
        max_tokens: int | None = None,
        max_cost_usd: float | None = None,
        clock: Clock = time.monotonic,
    ) -> None:
        _check_limit("max_turns", max_turns)
        _check_limit("step_timeout_s", step_timeout_s)
        _check_limit("wall_clock_s", wall_clock_s)
        _check_limit("max_tokens", max_tokens)
        _check_limit("max_cost_usd", max_cost_usd)
        self.max_turns = max_turns
        self.step_timeout_s = step_timeout_s
        self.wall_clock_s = wall_clock_s
        self.max_tokens = max_tokens
        self.max_cost_usd = max_cost_usd
        self._clock = clock
        self._started = clock()
        self.turns = 0
        self.tokens = 0
        self.cost_usd = 0.0

    def record_turn(self) -> None:
        """Count one turn."""
        self.turns += 1

    def record_usage(self, tokens: int = 0, cost_usd: float = 0.0) -> None:
        """Add the usage of one model call.

        Raises:
            ValueError: If an amount is negative or not finite. Nothing is added.
        """
        for name, value in (("tokens", tokens), ("cost_usd", cost_usd)):
            if not (math.isfinite(value) and value >= 0):
                raise ValueError(f"{name} must be zero or more, got {value}")
        self.tokens += tokens
        self.cost_usd += cost_usd

    def elapsed_s(self) -> float:
        """Seconds since the budget was created."""
        return self._clock() - self._started

    def step_timeout(self) -> float | None:
        """Seconds the next step may take, or None if unlimited.

        The smaller of the step timeout and the wall-clock time left.
        """
        limits = []
        if self.step_timeout_s is not None:
            limits.append(self.step_timeout_s)
        if self.wall_clock_s is not None:
            limits.append(max(0.0, self.wall_clock_s - self.elapsed_s()))
        return min(limits, default=None)

    def check(self) -> TerminationStatus | None:
        """Return why the run must stop, or None if another step is allowed.

        When several limits are used up, time wins over tokens and cost, which
        win over turns.
        """
        if self.wall_clock_s is not None and self.elapsed_s() >= self.wall_clock_s:
            return TerminationStatus.TIMEOUT
        if (self.max_tokens is not None and self.tokens >= self.max_tokens) or (
            self.max_cost_usd is not None and self.cost_usd >= self.max_cost_usd
        ):
            return TerminationStatus.BUDGET_EXCEEDED
        if self.turns >= self.max_turns:
            return TerminationStatus.MAX_TURNS_REACHED
        return None
