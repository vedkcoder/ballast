"""The model client contract and a scripted model for tests.

The loop talks to a model only through ModelClient: messages and tool specs go
in, one assistant message with tool calls and usage comes out. Provider
adapters (Phase 2) implement it; ScriptedModel implements it for tests.

Messages are immutable, reject unknown fields and round-trip through JSON. Tool
call arguments are kept exactly as the model sent them, valid or not: the
dispatcher validates them, so a malformed call can be reported back to the
model instead of failing here.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from harness.core.dispatch import ToolSpec


class _Frozen(BaseModel):
    model_config = ConfigDict(
        frozen=True, extra="forbid", strict=True, validate_default=True
    )


class Role(StrEnum):
    """Who wrote a message."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ToolCall(_Frozen):
    """One tool call requested by the model.

    Attributes:
        id: Links the call to the tool message that answers it.
        name: Tool name as the model sent it; it may not exist.
        arguments: Arguments as the model sent them; any JSON value, so a
            malformed call can still be represented and reported.
    """

    id: str = Field(min_length=1)
    name: str
    arguments: JsonValue = None


class Message(_Frozen):
    """One message in the conversation.

    Attributes:
        role: Who wrote it.
        content: Its text. May be empty, for example for an assistant message
            that only calls tools.
        tool_calls: Calls requested by the model. Assistant messages only.
        tool_call_id: Which call a tool message answers. Required for tool
            messages and forbidden for the others.
    """

    role: Role
    content: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _check_role_fields(self) -> Self:
        if self.tool_calls and self.role is not Role.ASSISTANT:
            raise ValueError("only assistant messages can carry tool calls")
        if (self.role is Role.TOOL) != (self.tool_call_id is not None):
            raise ValueError("tool_call_id is required for tool messages only")
        ids = [call.id for call in self.tool_calls]
        if len(ids) != len(set(ids)):
            raise ValueError(f"tool call ids must be unique, got {ids}")
        return self

    @classmethod
    def system(cls, content: str) -> Message:
        """A system message."""
        return cls(role=Role.SYSTEM, content=content)

    @classmethod
    def user(cls, content: str) -> Message:
        """A user message."""
        return cls(role=Role.USER, content=content)

    @classmethod
    def assistant(cls, content: str = "", *tool_calls: ToolCall) -> Message:
        """An assistant message, optionally calling tools."""
        return cls(role=Role.ASSISTANT, content=content, tool_calls=tool_calls)

    @classmethod
    def tool(cls, tool_call_id: str, content: str) -> Message:
        """The answer to the tool call with the given id."""
        return cls(role=Role.TOOL, content=content, tool_call_id=tool_call_id)


class Usage(_Frozen):
    """What one model call used.

    Attributes:
        input_tokens: Prompt tokens.
        output_tokens: Completion tokens.
        cost_usd: Cost of the call, or 0 when unknown.
    """

    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0, allow_inf_nan=False)

    @property
    def total_tokens(self) -> int:
        """Input and output tokens together, as Budget.record_usage expects."""
        return self.input_tokens + self.output_tokens


class ModelResponse(_Frozen):
    """The result of one model call.

    Attributes:
        message: The assistant message to append to the conversation.
        usage: What the call used.
    """

    message: Message
    usage: Usage = Field(default_factory=Usage)

    @model_validator(mode="after")
    def _check_role(self) -> Self:
        if self.message.role is not Role.ASSISTANT:
            raise ValueError(
                f"a response must be an assistant message, got {self.message.role}"
            )
        return self


@runtime_checkable
class ModelClient(Protocol):
    """Anything the loop can ask for the next assistant message."""

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec]
    ) -> ModelResponse:
        """Return the model's next message.

        Args:
            messages: The conversation so far, oldest first.
            tools: The tools the model may call.

        Raises:
            Exception: If the call fails. The loop ends the run with the
                "error" status; adapters raise typed exceptions (Phase 2).
        """
        ...


class ScriptExhaustedError(RuntimeError):
    """A ScriptedModel was called after its last scripted response."""


@dataclass(frozen=True)
class ModelCall:
    """What a ScriptedModel was given in one call."""

    messages: tuple[Message, ...]
    tools: tuple[ToolSpec, ...]

    @property
    def tool_names(self) -> tuple[str, ...]:
        """Names of the offered tools, in order."""
        return tuple(spec.name for spec in self.tools)


ScriptStep = ModelResponse | Message | Exception


class ScriptedModel:
    """A ModelClient that replays a fixed script, for tests.

    Each call returns the next step of the script. A Message step is returned
    with zero usage, and an Exception step is raised, to simulate a failing
    provider. The same script driven by the same loop gives the same run every
    time: each response is a fresh copy, so a caller that changes one cannot
    change a later run.

    Args:
        script: The steps, in order. Messages must be assistant messages.

    Raises:
        ValueError: If a Message step is not an assistant message.
        TypeError: If a step is not a ModelResponse, Message or Exception.
    """

    def __init__(self, script: Iterable[ScriptStep]) -> None:
        steps: list[ModelResponse | Exception] = []
        for index, step in enumerate(script):
            if isinstance(step, Message):
                steps.append(ModelResponse(message=step))
            elif isinstance(step, ModelResponse | Exception):
                steps.append(step)
            else:
                raise TypeError(
                    f"script step {index} is a {type(step).__name__}, "
                    "expected ModelResponse, Message or Exception"
                )
        self._script = tuple(steps)
        self._next = 0
        self.calls: list[ModelCall] = []

    @property
    def remaining(self) -> int:
        """Steps not used yet."""
        return len(self._script) - self._next

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSpec]
    ) -> ModelResponse:
        """Record the call and return or raise the next step.

        Raises:
            ScriptExhaustedError: If every step has been used.
            Exception: The next step, if it is an exception.
        """
        self.calls.append(ModelCall(messages=tuple(messages), tools=tuple(tools)))
        if self._next >= len(self._script):
            raise ScriptExhaustedError(
                f"call {len(self.calls)} has no scripted response "
                f"(the script has {len(self._script)} steps)"
            )
        step = self._script[self._next]
        self._next += 1
        if isinstance(step, Exception):
            raise step
        return step.model_copy(deep=True)
