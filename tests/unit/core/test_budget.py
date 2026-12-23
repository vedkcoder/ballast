from __future__ import annotations

from typing import Any

import pytest

from harness.core.budget import Budget
from harness.core.types import TerminationStatus


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_fresh_budget_allows_a_step() -> None:
    budget = Budget(max_turns=1)
    assert budget.check() is None
    assert budget.step_timeout() is None


def test_max_turns_boundary() -> None:
    budget = Budget(max_turns=2)
    budget.record_turn()
    assert budget.check() is None
    budget.record_turn()
    assert budget.check() is TerminationStatus.MAX_TURNS_REACHED


def test_wall_clock_boundary() -> None:
    clock = FakeClock()
    budget = Budget(max_turns=5, wall_clock_s=10, clock=clock)
    clock.now += 9.5
    assert budget.check() is None
    clock.now += 0.5
    assert budget.check() is TerminationStatus.TIMEOUT


def test_token_boundary() -> None:
    budget = Budget(max_turns=5, max_tokens=100)
    budget.record_usage(tokens=99)
    assert budget.check() is None
    budget.record_usage(tokens=1)
    assert budget.check() is TerminationStatus.BUDGET_EXCEEDED


def test_cost_boundary() -> None:
    budget = Budget(max_turns=5, max_cost_usd=0.5)
    budget.record_usage(cost_usd=0.25)
    assert budget.check() is None
    budget.record_usage(cost_usd=0.25)
    assert budget.check() is TerminationStatus.BUDGET_EXCEEDED


def test_precedence_when_several_limits_are_used_up() -> None:
    clock = FakeClock()
    budget = Budget(max_turns=1, max_tokens=1, wall_clock_s=1, clock=clock)
    budget.record_turn()
    budget.record_usage(tokens=1)
    assert budget.check() is TerminationStatus.BUDGET_EXCEEDED
    clock.now += 1
    assert budget.check() is TerminationStatus.TIMEOUT


def test_step_timeout_shrinks_with_the_time_left() -> None:
    clock = FakeClock()
    budget = Budget(max_turns=5, step_timeout_s=4, wall_clock_s=10, clock=clock)
    assert budget.step_timeout() == 4
    clock.now += 7
    assert budget.step_timeout() == 3
    clock.now += 30
    assert budget.step_timeout() == 0


def test_step_timeout_without_a_wall_clock() -> None:
    assert Budget(max_turns=1, step_timeout_s=4).step_timeout() == 4


@pytest.mark.parametrize(
    "limits",
    [
        {"max_turns": 0},
        {"max_turns": 1, "step_timeout_s": -1},
        {"max_turns": 1, "wall_clock_s": float("nan")},
        {"max_turns": 1, "max_tokens": 0},
        {"max_turns": 1, "max_cost_usd": float("inf")},
    ],
)
def test_invalid_limits_are_rejected(limits: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        Budget(**limits)


@pytest.mark.parametrize(
    "usage",
    [{"tokens": -1}, {"cost_usd": -0.1}, {"tokens": 5, "cost_usd": float("nan")}],
)
def test_invalid_usage_is_rejected_and_not_counted(usage: dict[str, Any]) -> None:
    budget = Budget(max_turns=1)
    with pytest.raises(ValueError):
        budget.record_usage(**usage)
    assert (budget.tokens, budget.cost_usd) == (0, 0.0)
