"""Integration: the dispatcher running a workspace-confined tool under a budget."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

from harness.core.budget import Budget
from harness.core.dispatch import TIMEOUT, TOOL_ERROR, Dispatcher, ToolSpec
from harness.core.types import ToolResult
from harness.core.workspace import Workspace

READ_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"path": {"type": "string"}},
    "required": ["path"],
    "additionalProperties": False,
}


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _read_tool(workspace: Workspace) -> ToolSpec:
    def read(path: str) -> ToolResult:
        text = workspace.resolve(path).read_text(encoding="utf-8")
        return ToolResult(ok=True, output=text, cwd=str(workspace.root))

    return ToolSpec(
        name="read", description="Read a file", parameters=READ_SCHEMA, handler=read
    )


def test_workspace_escape_is_reported_to_the_model(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("inside", encoding="utf-8")
    dispatcher = Dispatcher([_read_tool(Workspace(tmp_path))])

    inside = dispatcher.dispatch("read", {"path": "a.txt"})
    outside = dispatcher.dispatch("read", {"path": "../secret.txt"})

    assert inside.ok
    assert inside.output == "inside"
    assert not outside.ok
    assert outside.error == TOOL_ERROR
    assert "WorkspaceError: path is outside the workspace" in outside.output


def test_exhausted_wall_clock_stops_the_tool_from_running(tmp_path: Path) -> None:
    clock = FakeClock()
    budget = Budget(max_turns=5, wall_clock_s=10, clock=clock)
    dispatcher = Dispatcher([_read_tool(Workspace(tmp_path))])

    clock.now = 10
    result = dispatcher.dispatch(
        "read", {"path": "a.txt"}, timeout_s=budget.step_timeout()
    )

    assert result.error == TIMEOUT
    assert "no time is left" in result.output


def test_step_timeout_from_the_budget_bounds_the_handler() -> None:
    release = threading.Event()

    def slow(path: str) -> ToolResult:
        release.wait(5)
        return ToolResult(ok=True)

    budget = Budget(max_turns=5, step_timeout_s=0.05)
    spec = ToolSpec(name="slow", description="", parameters=READ_SCHEMA, handler=slow)
    try:
        result = Dispatcher([spec]).dispatch(
            "slow", {"path": "x"}, timeout_s=budget.step_timeout()
        )
    finally:
        release.set()

    assert result.error == TIMEOUT
    assert budget.check() is None  # a tool timeout does not end the run by itself


@pytest.mark.parametrize("path", ["missing.txt", ""])
def test_handler_failures_keep_the_dispatcher_usable(tmp_path: Path, path: str) -> None:
    (tmp_path / "a.txt").write_text("ok", encoding="utf-8")
    dispatcher = Dispatcher([_read_tool(Workspace(tmp_path))])

    failed = dispatcher.dispatch("read", {"path": path})
    after = dispatcher.dispatch("read", {"path": "a.txt"})

    assert failed.error == TOOL_ERROR
    assert after.ok
