"""Integration: a scripted model driving real tool specs under a budget.

A hand-written driver stands in for the loop (P1-08): it sends the
conversation to the model, runs each requested call through ToolSpec.invoke and
answers with a tool message, until the model stops calling tools.
"""

from __future__ import annotations

from typing import Any

from harness.core.budget import Budget
from harness.core.dispatch import VALIDATION_ERROR, ToolSpec
from harness.core.model import (
    Message,
    ModelClient,
    ModelResponse,
    Role,
    ScriptedModel,
    ToolCall,
    Usage,
)
from harness.core.types import ToolResult

ADD_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
    "required": ["a", "b"],
    "additionalProperties": False,
}


def _add(a: int, b: int) -> ToolResult:
    return ToolResult(ok=True, output=str(a + b))


ADD = ToolSpec(
    name="add", description="Add two integers", parameters=ADD_SCHEMA, handler=_add
)


def _drive(model: ModelClient, budget: Budget) -> list[Message]:
    tools = [ADD]
    by_name = {spec.name: spec for spec in tools}
    transcript = [Message.user("What is 2 + 3?")]
    while budget.check() is None:
        response = model.complete(transcript, tools)
        budget.record_turn()
        budget.record_usage(response.usage.total_tokens, response.usage.cost_usd)
        transcript.append(response.message)
        if not response.message.tool_calls:
            break
        for call in response.message.tool_calls:
            result = by_name[call.name].invoke(call.arguments)
            text = result.output if result.ok else f"[{result.error}] {result.output}"
            transcript.append(Message.tool(call.id, text))
    return transcript


def _script() -> list[ModelResponse | Message]:
    return [
        ModelResponse(
            message=Message.assistant(
                "", ToolCall(id="c1", name="add", arguments={"a": "2", "b": 3})
            ),
            usage=Usage(input_tokens=40, output_tokens=10, cost_usd=0.001),
        ),
        ModelResponse(
            message=Message.assistant(
                "", ToolCall(id="c2", name="add", arguments={"a": 2, "b": 3})
            ),
            usage=Usage(input_tokens=60, output_tokens=10, cost_usd=0.001),
        ),
        Message.assistant("2 + 3 = 5"),
    ]


def test_bad_call_is_reported_back_and_the_model_recovers() -> None:
    model = ScriptedModel(_script())
    budget = Budget(max_turns=10)

    transcript = _drive(model, budget)

    roles = [m.role for m in transcript]
    assert roles == [
        Role.USER,
        Role.ASSISTANT,
        Role.TOOL,
        Role.ASSISTANT,
        Role.TOOL,
        Role.ASSISTANT,
    ]
    assert transcript[2].tool_call_id == "c1"
    assert transcript[2].content.startswith(f"[{VALIDATION_ERROR}]")
    assert "$.a" in transcript[2].content
    assert transcript[4].content == "5"
    assert transcript[-1].content == "2 + 3 = 5"
    # The second call saw the validation error from the first one.
    assert model.calls[1].messages[-1] == transcript[2]
    assert all(call.tool_names == ("add",) for call in model.calls)


def test_usage_reaches_the_budget() -> None:
    budget = Budget(max_turns=10)
    _drive(ScriptedModel(_script()), budget)
    assert budget.turns == 3
    assert budget.tokens == 120
    assert abs(budget.cost_usd - 0.002) < 1e-12


def test_token_cap_stops_the_conversation_before_the_script_ends() -> None:
    model = ScriptedModel(_script())
    budget = Budget(max_turns=10, max_tokens=50)

    transcript = _drive(model, budget)

    assert model.remaining == 2
    assert transcript[-1].role is Role.TOOL


def test_transcript_survives_a_json_round_trip() -> None:
    transcript = _drive(ScriptedModel(_script()), Budget(max_turns=10))
    restored = [Message.model_validate_json(m.model_dump_json()) for m in transcript]
    assert restored == transcript
