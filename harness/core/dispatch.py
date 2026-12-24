"""Tool definitions, argument validation and dispatch."""

from __future__ import annotations

import copy
import functools
import logging
import math
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry

from harness.core.budget import Clock
from harness.core.types import ToolResult

VALIDATION_ERROR = "validation_error"
UNKNOWN_TOOL = "unknown_tool"
TOOL_ERROR = "tool_error"
TIMEOUT = "timeout"

logger = logging.getLogger(__name__)

_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
_MAX_ERRORS = 5
_MAX_MESSAGE = 200
_MAX_ERROR_TEXT = 500


@dataclass(frozen=True)
class ToolSpec:
    """A tool the model can call.

    Attributes:
        name: Letters, digits, "_" or "-", at most 64 characters.
        description: What the model is told the tool does.
        parameters: JSON Schema (draft 2020-12) of type "object" describing the
            arguments. Remote references are never fetched.
        handler: Called with the arguments as keyword arguments.
        risk_tier: 0 read-only, 1 reversible, 2 irreversible. Not enforced yet;
            defaults to the strictest.

    Raises:
        ValueError: If a field is invalid.
    """

    name: str
    description: str
    parameters: Mapping[str, Any]
    handler: Callable[..., ToolResult]
    risk_tier: int = 2

    def __post_init__(self) -> None:
        if not _NAME.fullmatch(self.name):
            raise ValueError(f"invalid tool name: {self.name!r}")
        if self.risk_tier not in (0, 1, 2):
            raise ValueError(f"risk_tier must be 0, 1 or 2, got {self.risk_tier}")
        schema = copy.deepcopy(dict(self.parameters))
        if schema.get("type") != "object":
            raise ValueError(f"{self.name}: parameters must have type 'object'")
        try:
            Draft202012Validator.check_schema(schema)
        except Exception as exc:
            raise ValueError(f"{self.name}: invalid parameter schema: {exc}") from exc
        object.__setattr__(self, "parameters", schema)

    def validate_args(self, args: object) -> ToolResult | None:
        """Check arguments against the schema.

        Returns:
            None if they are valid, otherwise a failed ToolResult that tells the
            model what to fix. Never raises.
        """
        try:
            validator = Draft202012Validator(self.parameters, registry=Registry())
            errors = sorted(validator.iter_errors(args), key=lambda e: e.json_path)
            if not errors:
                return None
            lines = [
                f"{e.json_path}: {e.message}"[:_MAX_MESSAGE]
                for e in errors[:_MAX_ERRORS]
            ]
            if len(errors) > _MAX_ERRORS:
                lines.append(f"and {len(errors) - _MAX_ERRORS} more")
        except Exception as exc:  # e.g. unresolvable $ref or too deeply nested
            lines = [f"could not validate: {type(exc).__name__}"]
        return ToolResult(
            ok=False,
            error=VALIDATION_ERROR,
            output=f"Invalid arguments for {self.name}:\n" + "\n".join(lines),
        )

    def invoke(self, args: object) -> ToolResult:
        """Validate the arguments and, only if they are valid, run the handler.

        Exceptions from the handler are not caught here.
        """
        failure = self.validate_args(args)
        if failure is not None:
            return failure
        assert isinstance(args, dict)  # the schema requires an object
        return self.handler(**args)


class _HandlerTimeout(Exception):
    """The handler did not finish in time."""


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _call_with_timeout(fn: Callable[[], object], timeout_s: float, name: str) -> object:
    """Run fn in a daemon thread and wait at most timeout_s seconds for it.

    Raises:
        _HandlerTimeout: If fn has not finished in time. It keeps running.
        BaseException: Whatever fn raised, re-raised in the calling thread.
    """
    outcome: list[tuple[bool, object]] = []

    def target() -> None:
        try:
            outcome.append((True, fn()))
        except BaseException as exc:  # handed to the calling thread below
            outcome.append((False, exc))

    thread = threading.Thread(target=target, name=f"tool-{name}", daemon=True)
    thread.start()
    thread.join(timeout_s)
    if not outcome:
        raise _HandlerTimeout
    finished, value = outcome[0]
    if not finished:
        assert isinstance(value, BaseException)
        raise value
    return value


class Dispatcher:
    """Runs the model's tool calls and turns every failure into a ToolResult.

    Args:
        specs: The tools, in the order they are offered to the model.
        clock: Returns seconds from a monotonic source; used for duration_ms.

    Raises:
        ValueError: If two tools share a name.
    """

    def __init__(
        self, specs: Iterable[ToolSpec], *, clock: Clock = time.monotonic
    ) -> None:
        self._specs: dict[str, ToolSpec] = {}
        for spec in specs:
            if spec.name in self._specs:
                raise ValueError(f"duplicate tool name: {spec.name!r}")
            self._specs[spec.name] = spec
        self._clock = clock

    @property
    def specs(self) -> tuple[ToolSpec, ...]:
        """The tools, in registration order."""
        return tuple(self._specs.values())

    def dispatch(
        self, name: str, args: object, *, timeout_s: float | None = None
    ) -> ToolResult:
        """Look up a tool, validate the arguments and run the handler.

        A handler that times out is abandoned, not stopped: Python cannot kill
        a thread, so it keeps running in the background. Tools that start
        processes must enforce their own limits (P1-13 does for run_command).

        Args:
            name: Tool name as the model sent it.
            args: Arguments as the model sent them.
            timeout_s: Most seconds the handler may run, usually
                Budget.step_timeout(). None or infinity means no limit. Zero,
                less or NaN means no time is left, and the handler is not run.

        Returns:
            The handler's result, or a failed result whose error is
            "unknown_tool", "validation_error", "tool_error" or "timeout".
            duration_ms is filled in when the handler left it at 0.

        Raises:
            BaseException: Only what the handler raised that is not an
                Exception, such as KeyboardInterrupt, so a user abort still
                stops the run.
        """
        start = self._clock()
        result = self._dispatch(name, args, timeout_s)
        if result.duration_ms == 0:
            elapsed_ms = round((self._clock() - start) * 1000)
            result = result.model_copy(update={"duration_ms": max(0, elapsed_ms)})
        return result

    def _dispatch(
        self, name: object, args: object, timeout_s: float | None
    ) -> ToolResult:
        spec = self._specs.get(name) if isinstance(name, str) else None
        if spec is None:
            available = ", ".join(self._specs) or "none"
            return ToolResult(
                ok=False,
                error=UNKNOWN_TOOL,
                output=f"Unknown tool {_clip(repr(name), 80)}. "
                f"Available tools: {available}.",
            )
        failure = spec.validate_args(args)
        if failure is not None:
            return failure
        assert isinstance(args, dict)  # the schema requires an object
        if timeout_s is not None and math.isinf(timeout_s) and timeout_s > 0:
            timeout_s = None
        if timeout_s is not None and not timeout_s > 0:
            return ToolResult(
                ok=False,
                error=TIMEOUT,
                output=f"{spec.name} was not run: no time is left in the budget.",
            )
        call = functools.partial(spec.handler, **args)
        try:
            value = (
                call()
                if timeout_s is None
                else _call_with_timeout(call, timeout_s, spec.name)
            )
        except _HandlerTimeout:
            return ToolResult(
                ok=False,
                error=TIMEOUT,
                output=f"{spec.name} did not finish within {timeout_s:g} s.",
            )
        except Exception as exc:
            logger.warning("tool %s raised", spec.name, exc_info=exc)
            detail = _clip(f"{type(exc).__name__}: {exc}", _MAX_ERROR_TEXT)
            return ToolResult(
                ok=False, error=TOOL_ERROR, output=f"{spec.name} failed: {detail}"
            )
        if not isinstance(value, ToolResult):
            return ToolResult(
                ok=False,
                error=TOOL_ERROR,
                output=f"{spec.name} failed: the handler returned "
                f"{type(value).__name__}, not a ToolResult.",
            )
        return value
