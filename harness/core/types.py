"""Core value types shared by the loop, the tools and the event log.

All models are immutable, reject unknown fields and do not coerce types, so a
value read back from JSON is equal to the one that was written.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    model_validator,
)


class TerminationStatus(StrEnum):
    """Why a run ended."""

    COMPLETED = "completed"
    MAX_TURNS_REACHED = "max_turns_reached"
    BUDGET_EXCEEDED = "budget_exceeded"
    TIMEOUT = "timeout"
    USER_ABORTED = "user_aborted"
    ERROR = "error"


class TurnState(StrEnum):
    """State of the loop within one turn."""

    OBSERVE = "OBSERVE"
    PLAN = "PLAN"
    ACT = "ACT"
    EVALUATE = "EVALUATE"


class _FrozenDict(Mapping[str, str]):
    """Read-only mapping that, unlike MappingProxyType, can be copied and pickled."""

    def __init__(self, data: Mapping[str, str]) -> None:
        self._data = dict(data)

    def __getitem__(self, key: str) -> str:
        return self._data[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return repr(self._data)


EnvOverrides = Annotated[
    Mapping[str, str],
    AfterValidator(_FrozenDict),
    PlainSerializer(dict, return_type=dict[str, str]),
]


class _Frozen(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, validate_default=True
    )


class Page(_Frozen):
    """Which part of a larger result was returned.

    The producing tool defines the unit (lines, matches, entries).

    Attributes:
        total: Number of units in the full result.
        returned_range: First and last unit returned, 1-indexed and inclusive,
            or None when nothing was returned.
        has_more: Whether any of the full result was left out.
    """

    total: int = Field(ge=0)
    returned_range: tuple[int, int] | None
    has_more: bool

    @model_validator(mode="after")
    def _check_range(self) -> Self:
        if self.returned_range is not None:
            start, end = self.returned_range
            if not 1 <= start <= end <= self.total:
                raise ValueError(
                    f"returned_range {self.returned_range} is outside 1..{self.total}"
                )
        return self


Truncation = Page


class ToolResult(_Frozen):
    """Outcome of one tool call.

    Attributes:
        ok: Whether the call succeeded.
        output: Text returned to the model.
        error: Error code such as "validation_error". Required when ok is False
            and forbidden when ok is True.
        exit_code: Process exit code, for tools that run a process.
        duration_ms: How long the call took.
        cwd: Working directory the call ran in.
        env_overrides: Environment variables set on top of the inherited ones.
        truncation: Set when the output is part of a larger result.
    """

    ok: bool
    output: str = ""
    error: str | None = None
    exit_code: int | None = None
    duration_ms: int = Field(default=0, ge=0)
    cwd: str | None = None
    env_overrides: EnvOverrides = Field(default_factory=dict)
    truncation: Truncation | None = None

    @model_validator(mode="after")
    def _check_error(self) -> Self:
        if self.ok and self.error is not None:
            raise ValueError("a successful result cannot carry an error")
        if not self.ok and not self.error:
            raise ValueError("a failed result needs an error code")
        return self
