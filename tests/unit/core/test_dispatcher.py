from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from harness.core.dispatch import (
    TIMEOUT,
    TOOL_ERROR,
    UNKNOWN_TOOL,
    VALIDATION_ERROR,
    Dispatcher,
    ToolSpec,
)
from harness.core.types import ToolResult

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": False,
}


def _spec(name: str, handler: Callable[..., Any]) -> ToolSpec:
    return ToolSpec(name=name, description=name, parameters=SCHEMA, handler=handler)


def _echo(text: str) -> ToolResult:
    return ToolResult(ok=True, output=text)


def _clock(*times: float) -> Callable[[], float]:
    values: Iterator[float] = iter(times)
    return lambda: next(values)


def test_valid_call_returns_the_handler_result() -> None:
    result = Dispatcher([_spec("echo", _echo)]).dispatch("echo", {"text": "hi"})
    assert result.ok
    assert result.output == "hi"


def test_unknown_tool_lists_the_available_tools() -> None:
    dispatcher = Dispatcher([_spec("echo", _echo), _spec("other", _echo)])
    result = dispatcher.dispatch("ech0", {"text": "hi"})
    assert not result.ok
    assert result.error == UNKNOWN_TOOL
    assert "'ech0'" in result.output
    assert "echo, other" in result.output


@pytest.mark.parametrize("name", [None, 3, ["echo"], "x" * 10_000])
def test_malformed_tool_name_is_unknown_not_an_exception(name: Any) -> None:
    result = Dispatcher([_spec("echo", _echo)]).dispatch(name, {"text": "hi"})
    assert result.error == UNKNOWN_TOOL
    assert len(result.output) < 200


def test_unknown_tool_with_no_tools_registered() -> None:
    result = Dispatcher([]).dispatch("echo", {})
    assert result.error == UNKNOWN_TOOL
    assert "Available tools: none." in result.output


def test_validation_failure_never_reaches_the_handler() -> None:
    calls: list[str] = []

    def handler(text: str) -> ToolResult:
        calls.append(text)
        return ToolResult(ok=True)

    result = Dispatcher([_spec("echo", handler)]).dispatch("echo", {"text": 1})
    assert result.error == VALIDATION_ERROR
    assert calls == []


@pytest.mark.parametrize("timeout_s", [None, 5.0])
def test_handler_exception_becomes_a_tool_error(
    timeout_s: float | None, caplog: pytest.LogCaptureFixture
) -> None:
    def handler(text: str) -> ToolResult:
        raise RuntimeError(f"boom: {text}")

    dispatcher = Dispatcher([_spec("echo", handler)])
    with caplog.at_level(logging.WARNING, logger="harness.core.dispatch"):
        result = dispatcher.dispatch("echo", {"text": "hi"}, timeout_s=timeout_s)
    assert not result.ok
    assert result.error == TOOL_ERROR
    assert result.output == "echo failed: RuntimeError: boom: hi"
    assert "tool echo raised" in caplog.text


def test_tool_error_message_is_bounded() -> None:
    def handler(text: str) -> ToolResult:
        raise ValueError("x" * 10_000)

    result = Dispatcher([_spec("echo", handler)]).dispatch("echo", {"text": "hi"})
    assert result.error == TOOL_ERROR
    assert len(result.output) < 600
    assert result.output.endswith("...")


@pytest.mark.parametrize("timeout_s", [None, 5.0])
def test_handler_returning_the_wrong_type_is_a_tool_error(
    timeout_s: float | None,
) -> None:
    dispatcher = Dispatcher([_spec("echo", lambda text: text)])
    result = dispatcher.dispatch("echo", {"text": "hi"}, timeout_s=timeout_s)
    assert result.error == TOOL_ERROR
    assert "returned str, not a ToolResult" in result.output


def test_handler_that_overruns_times_out() -> None:
    release = threading.Event()
    started = threading.Event()

    def handler(text: str) -> ToolResult:
        started.set()
        release.wait(5)
        return ToolResult(ok=True)

    try:
        result = Dispatcher([_spec("echo", handler)]).dispatch(
            "echo", {"text": "hi"}, timeout_s=0.05
        )
    finally:
        release.set()
    assert started.is_set()
    assert not result.ok
    assert result.error == TIMEOUT
    assert result.output == "echo did not finish within 0.05 s."
    assert result.duration_ms >= 40


def test_handler_that_finishes_in_time_is_not_a_timeout() -> None:
    result = Dispatcher([_spec("echo", _echo)]).dispatch(
        "echo", {"text": "hi"}, timeout_s=5.0
    )
    assert result.ok
    assert result.output == "hi"


@pytest.mark.parametrize("timeout_s", [0.0, -1.0, float("nan"), float("-inf")])
def test_no_time_left_means_the_handler_is_not_run(timeout_s: float) -> None:
    calls: list[str] = []

    def handler(text: str) -> ToolResult:
        calls.append(text)
        return ToolResult(ok=True)

    result = Dispatcher([_spec("echo", handler)]).dispatch(
        "echo", {"text": "hi"}, timeout_s=timeout_s
    )
    assert result.error == TIMEOUT
    assert "no time is left" in result.output
    assert calls == []


def test_infinite_timeout_runs_in_the_calling_thread() -> None:
    threads: list[threading.Thread] = []

    def handler(text: str) -> ToolResult:
        threads.append(threading.current_thread())
        return ToolResult(ok=True)

    result = Dispatcher([_spec("echo", handler)]).dispatch(
        "echo", {"text": "hi"}, timeout_s=float("inf")
    )
    assert result.ok
    assert threads == [threading.current_thread()]


@pytest.mark.parametrize("timeout_s", [None, 5.0])
def test_user_abort_is_not_swallowed(timeout_s: float | None) -> None:
    def handler(text: str) -> ToolResult:
        raise KeyboardInterrupt

    dispatcher = Dispatcher([_spec("echo", handler)])
    with pytest.raises(KeyboardInterrupt):
        dispatcher.dispatch("echo", {"text": "hi"}, timeout_s=timeout_s)


def test_duration_is_measured_when_the_handler_leaves_it_unset() -> None:
    dispatcher = Dispatcher([_spec("echo", _echo)], clock=_clock(10.0, 10.25))
    assert dispatcher.dispatch("echo", {"text": "hi"}).duration_ms == 250


def test_duration_is_measured_for_failures_too() -> None:
    dispatcher = Dispatcher([], clock=_clock(10.0, 10.003))
    assert dispatcher.dispatch("echo", {}).duration_ms == 3


def test_duration_reported_by_the_handler_is_kept() -> None:
    def handler(text: str) -> ToolResult:
        return ToolResult(ok=True, duration_ms=7)

    dispatcher = Dispatcher([_spec("echo", handler)], clock=_clock(10.0, 20.0))
    assert dispatcher.dispatch("echo", {"text": "hi"}).duration_ms == 7


def test_clock_going_backwards_does_not_give_a_negative_duration() -> None:
    dispatcher = Dispatcher([_spec("echo", _echo)], clock=_clock(10.0, 9.0))
    assert dispatcher.dispatch("echo", {"text": "hi"}).duration_ms == 0


def test_specs_keep_registration_order() -> None:
    first, second = _spec("b", _echo), _spec("a", _echo)
    assert Dispatcher([first, second]).specs == (first, second)


def test_duplicate_tool_names_are_rejected() -> None:
    with pytest.raises(ValueError, match="duplicate tool name: 'echo'"):
        Dispatcher([_spec("echo", _echo), _spec("echo", _echo)])
