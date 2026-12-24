from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from harness.core.dispatch import ToolSpec
from harness.core.model import (
    Message,
    ModelClient,
    ModelResponse,
    Role,
    ScriptedModel,
    ScriptExhaustedError,
    ScriptStep,
    ToolCall,
    Usage,
)
from harness.core.types import ToolResult


def _spec(name: str) -> ToolSpec:
    return ToolSpec(
        name=name,
        description=name,
        parameters={"type": "object"},
        handler=lambda: ToolResult(ok=True),
    )


def _call(call_id: str = "c1", name: str = "read", arguments: Any = None) -> ToolCall:
    return ToolCall(id=call_id, name=name, arguments=arguments)


# --- messages ---------------------------------------------------------------


def test_constructors_set_the_role() -> None:
    assert Message.system("s").role is Role.SYSTEM
    assert Message.user("u").role is Role.USER
    assert Message.assistant("a").role is Role.ASSISTANT
    tool = Message.tool("c1", "out")
    assert tool.role is Role.TOOL
    assert tool.tool_call_id == "c1"


def test_assistant_message_can_carry_tool_calls_without_text() -> None:
    message = Message.assistant("", _call("c1"), _call("c2"))
    assert message.content == ""
    assert [call.id for call in message.tool_calls] == ["c1", "c2"]


@pytest.mark.parametrize("role", [Role.SYSTEM, Role.USER, Role.TOOL])
def test_only_assistant_messages_carry_tool_calls(role: Role) -> None:
    tool_call_id = "c1" if role is Role.TOOL else None
    with pytest.raises(ValidationError, match="only assistant messages"):
        Message(role=role, tool_calls=(_call(),), tool_call_id=tool_call_id)


def test_tool_message_needs_a_call_id() -> None:
    with pytest.raises(ValidationError, match="tool_call_id is required"):
        Message(role=Role.TOOL, content="out")


@pytest.mark.parametrize("role", [Role.SYSTEM, Role.USER, Role.ASSISTANT])
def test_other_messages_cannot_have_a_call_id(role: Role) -> None:
    with pytest.raises(ValidationError, match="tool_call_id is required"):
        Message(role=role, tool_call_id="c1")


def test_call_ids_cannot_be_empty() -> None:
    with pytest.raises(ValidationError):
        Message.tool("", "out")
    with pytest.raises(ValidationError):
        _call(call_id="")


def test_tool_call_ids_must_be_unique() -> None:
    with pytest.raises(ValidationError, match="must be unique"):
        Message.assistant("", _call("c1"), _call("c1", name="other"))


@pytest.mark.parametrize(
    "arguments", [None, "not json {", ["a"], 3, {"path": "a", "nested": [1, 2.5]}]
)
def test_tool_call_keeps_arguments_as_sent(arguments: Any) -> None:
    assert _call(arguments=arguments).arguments == arguments


@pytest.mark.parametrize("arguments", [{1, 2}, (1, 2), object()])
def test_tool_call_arguments_must_be_json(arguments: Any) -> None:
    with pytest.raises(ValidationError):
        _call(arguments=arguments)


def test_messages_are_immutable_and_reject_unknown_fields() -> None:
    message = Message.user("hi")
    with pytest.raises(ValidationError):
        message.content = "changed"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        Message(role=Role.USER, name="bob")  # type: ignore[call-arg]


@pytest.mark.parametrize(
    "value",
    [
        Message.assistant("plan", _call("c1", arguments={"path": "a", "n": [1, None]})),
        Message.tool("c1", "line 1\r\nline 2\t\n"),
        ToolCall(id="c1", name="x", arguments="malformed"),
        Usage(input_tokens=3, output_tokens=4, cost_usd=0.25),
        ModelResponse(message=Message.assistant("done"), usage=Usage(input_tokens=1)),
    ],
)
def test_json_round_trip(value: BaseModel) -> None:
    assert type(value).model_validate_json(value.model_dump_json()) == value


# --- usage and responses ----------------------------------------------------


def test_usage_defaults_to_zero_and_totals_tokens() -> None:
    assert Usage().total_tokens == 0
    assert Usage(input_tokens=10, output_tokens=5).total_tokens == 15


@pytest.mark.parametrize(
    "fields",
    [
        {"input_tokens": -1},
        {"output_tokens": -1},
        {"cost_usd": -0.01},
        {"cost_usd": float("nan")},
        {"cost_usd": float("inf")},
    ],
)
def test_usage_rejects_impossible_values(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Usage(**fields)


@pytest.mark.parametrize(
    "message", [Message.user("u"), Message.system("s"), Message.tool("c1", "t")]
)
def test_response_must_be_an_assistant_message(message: Message) -> None:
    with pytest.raises(ValidationError, match="must be an assistant message"):
        ModelResponse(message=message)


def test_response_usage_defaults_to_zero() -> None:
    assert ModelResponse(message=Message.assistant("a")).usage == Usage()


# --- scripted model ---------------------------------------------------------


def test_scripted_model_is_a_model_client() -> None:
    assert isinstance(ScriptedModel([]), ModelClient)


def test_steps_are_returned_in_order() -> None:
    usage = Usage(input_tokens=7, output_tokens=2)
    model = ScriptedModel(
        [
            ModelResponse(message=Message.assistant("", _call()), usage=usage),
            Message.assistant("done"),
        ]
    )
    first = model.complete([Message.user("go")], [])
    second = model.complete([Message.user("go")], [])
    assert first.message.tool_calls == (_call(),)
    assert first.usage == usage
    assert second.message.content == "done"
    assert second.usage == Usage()


def test_exception_step_is_raised_and_the_script_continues() -> None:
    model = ScriptedModel([ConnectionError("provider down"), Message.assistant("ok")])
    with pytest.raises(ConnectionError, match="provider down"):
        model.complete([], [])
    assert model.complete([], []).message.content == "ok"


def test_exhausted_script_raises_a_clear_error() -> None:
    model = ScriptedModel([Message.assistant("only")])
    assert model.remaining == 1
    model.complete([], [])
    assert model.remaining == 0
    with pytest.raises(ScriptExhaustedError, match="call 2 has no scripted response"):
        model.complete([], [])
    assert model.remaining == 0


def test_non_assistant_message_step_is_rejected_up_front() -> None:
    with pytest.raises(ValidationError, match="must be an assistant message"):
        ScriptedModel([Message.assistant("ok"), Message.user("wrong")])


@pytest.mark.parametrize("step", ["text", None, {"role": "assistant"}])
def test_unknown_step_type_is_rejected_up_front(step: Any) -> None:
    with pytest.raises(TypeError, match="script step 1"):
        ScriptedModel([Message.assistant("ok"), step])


def test_calls_record_what_the_model_was_given() -> None:
    model = ScriptedModel([Message.assistant("a")])
    messages = [Message.system("s"), Message.user("u")]
    tools = [_spec("read"), _spec("write")]

    model.complete(messages, tools)
    messages.append(Message.user("added later"))
    tools.clear()

    (call,) = model.calls
    assert call.messages == (Message.system("s"), Message.user("u"))
    assert call.tool_names == ("read", "write")


def test_calls_are_recorded_even_when_the_step_raises() -> None:
    model = ScriptedModel([RuntimeError("boom")])
    with pytest.raises(RuntimeError):
        model.complete([Message.user("u")], [])
    with pytest.raises(ScriptExhaustedError):
        model.complete([Message.user("again")], [])
    assert [call.messages[0].content for call in model.calls] == ["u", "again"]


def test_changing_a_response_cannot_change_a_later_replay() -> None:
    script = [Message.assistant("", _call(arguments={"path": "a.py"}))]

    first = ScriptedModel(script).complete([], [])
    arguments = first.message.tool_calls[0].arguments
    assert isinstance(arguments, dict)
    arguments["path"] = "changed.py"

    second = ScriptedModel(script).complete([], [])
    assert second.message.tool_calls[0].arguments == {"path": "a.py"}


def _converse(model: ModelClient, tools: list[ToolSpec]) -> list[Message]:
    """A minimal driver: answer every tool call until the model stops calling."""
    transcript = [Message.system("You are a test."), Message.user("Fix the bug.")]
    for _ in range(10):
        message = model.complete(transcript, tools).message
        transcript.append(message)
        if not message.tool_calls:
            return transcript
        for call in message.tool_calls:
            transcript.append(
                Message.tool(call.id, f"{call.name} ran with {call.arguments}")
            )
    raise AssertionError("the conversation did not end")


def test_a_scripted_conversation_replays_identically() -> None:
    script: list[ScriptStep] = [
        ModelResponse(
            message=Message.assistant(
                "Reading.", _call("c1", "read", {"path": "a.py"})
            ),
            usage=Usage(input_tokens=20, output_tokens=5),
        ),
        Message.assistant(
            "",
            _call("c2", "write", {"path": "a.py", "text": "x = 1\n"}),
            _call("c3", "read", {"path": "a.py"}),
        ),
        Message.assistant("Fixed."),
    ]
    tools = [_spec("read"), _spec("write")]

    first, second = ScriptedModel(script), ScriptedModel(script)
    transcript_one = _converse(first, tools)
    transcript_two = _converse(second, tools)

    assert transcript_one == transcript_two
    assert [c.messages for c in first.calls] == [c.messages for c in second.calls]
    assert len(transcript_one) == 8
    assert transcript_one[-1] == Message.assistant("Fixed.")
    assert first.remaining == second.remaining == 0
