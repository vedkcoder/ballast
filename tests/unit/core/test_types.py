from __future__ import annotations

import copy
import pickle
from typing import Any

import pytest
from pydantic import ValidationError

from harness.core.types import (
    Page,
    TerminationStatus,
    ToolResult,
    Truncation,
    TurnState,
)


def _full_result() -> ToolResult:
    return ToolResult(
        ok=False,
        output="line 1\r\n\tünïcode\n",
        error="tool_error",
        exit_code=2,
        duration_ms=15,
        cwd="/work",
        env_overrides={"CI": "1"},
        truncation=Truncation(total=10, returned_range=(3, 7), has_more=True),
    )


def test_enum_values_match_the_plan() -> None:
    assert [s.value for s in TerminationStatus] == [
        "completed",
        "max_turns_reached",
        "budget_exceeded",
        "timeout",
        "user_aborted",
        "error",
    ]
    assert [s.value for s in TurnState] == ["OBSERVE", "PLAN", "ACT", "EVALUATE"]


@pytest.mark.parametrize(
    "value",
    [
        ToolResult(ok=True),
        _full_result(),
        Page(total=0, returned_range=None, has_more=False),
    ],
)
def test_json_round_trip(value: ToolResult | Page) -> None:
    assert type(value).model_validate_json(value.model_dump_json()) == value
    assert type(value).model_validate(value.model_dump()) == value


def test_result_is_immutable() -> None:
    result = _full_result()
    with pytest.raises(ValidationError):
        result.ok = True  # type: ignore[misc]
    with pytest.raises(TypeError):
        result.env_overrides["CI"] = "0"  # type: ignore[index]


def test_env_overrides_is_detached_from_the_caller() -> None:
    env = {"A": "1"}
    result = ToolResult(ok=True, env_overrides=env)
    env["A"] = "2"
    assert result.env_overrides == {"A": "1"}
    assert len(result.env_overrides) == 1
    assert repr(result.env_overrides) == "{'A': '1'}"


def test_result_can_be_copied_and_pickled() -> None:
    result = _full_result()
    assert copy.deepcopy(result) == result
    assert pickle.loads(pickle.dumps(result)) == result


@pytest.mark.parametrize(
    "fields",
    [
        {"ok": True, "error": "tool_error"},
        {"ok": False},
        {"ok": False, "error": ""},
        {"ok": "yes"},
        {"ok": True, "duration_ms": -1},
        {"ok": True, "env_overrides": {"A": 1}},
        {"ok": True, "surprise": 1},
    ],
)
def test_invalid_results_are_rejected(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ToolResult(**fields)


@pytest.mark.parametrize(
    ("total", "returned_range"),
    [(-1, None), (5, (0, 2)), (5, (3, 2)), (5, (4, 6)), (0, (1, 1))],
)
def test_invalid_pages_are_rejected(
    total: int, returned_range: tuple[int, int] | None
) -> None:
    with pytest.raises(ValidationError):
        Page(total=total, returned_range=returned_range, has_more=False)


@pytest.mark.parametrize("returned_range", [(1, 1), (1, 5), (5, 5)])
def test_page_range_boundaries_are_accepted(returned_range: tuple[int, int]) -> None:
    page = Page(total=5, returned_range=returned_range, has_more=True)
    assert page.returned_range == returned_range
