from __future__ import annotations

from typing import Any

import pytest

from harness.core.dispatch import VALIDATION_ERROR, ToolSpec
from harness.core.types import ToolResult

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"path": {"type": "string"}, "line": {"type": "integer"}},
    "required": ["path"],
    "additionalProperties": False,
}


def _spec(calls: list[dict] | None = None, **overrides: Any) -> ToolSpec:
    def handler(**kwargs: Any) -> ToolResult:
        if calls is not None:
            calls.append(kwargs)
        return ToolResult(ok=True, output="done")

    fields: dict[str, Any] = {
        "name": "read_file",
        "description": "Read a file",
        "parameters": SCHEMA,
        "handler": handler,
    }
    return ToolSpec(**{**fields, **overrides})


def test_valid_arguments_reach_the_handler() -> None:
    calls: list[dict] = []
    result = _spec(calls).invoke({"path": "a.py", "line": 3})
    assert result.ok
    assert calls == [{"path": "a.py", "line": 3}]


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"path": 1},
        {"path": "a", "line": "3"},
        {"path": "a", "extra": True},
        None,
        "path",
        ["a"],
    ],
)
def test_bad_arguments_never_reach_the_handler(args: object) -> None:
    calls: list[dict] = []
    result = _spec(calls).invoke(args)
    assert not result.ok
    assert result.error == VALIDATION_ERROR
    assert "read_file" in result.output
    assert calls == []


def test_message_names_the_bad_field() -> None:
    result = _spec().validate_args({"path": "a", "line": "3"})
    assert result is not None
    assert "$.line" in result.output


def test_message_is_bounded() -> None:
    spec = _spec(
        parameters={"type": "object", "additionalProperties": {"type": "integer"}}
    )
    result = spec.validate_args({f"k{i}": "x" * 10_000 for i in range(50)})
    assert result is not None
    assert len(result.output) < 1_200
    assert result.output.endswith("and 45 more")


@pytest.mark.parametrize(
    "ref", ["#/$defs/missing", "https://example.invalid/schema.json"]
)
def test_unresolvable_reference_is_a_failure_not_an_exception(ref: str) -> None:
    spec = _spec(parameters={"type": "object", "properties": {"a": {"$ref": ref}}})
    result = spec.validate_args({"a": 1})
    assert result is not None
    assert result.error == VALIDATION_ERROR


def test_later_changes_to_the_schema_have_no_effect() -> None:
    schema: dict[str, Any] = {"type": "object", "required": ["a"]}
    spec = _spec(parameters=schema)
    schema["required"].clear()
    assert spec.validate_args({}) is not None


def test_risk_tier_defaults_to_the_strictest() -> None:
    assert _spec().risk_tier == 2


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": ""},
        {"name": "has space"},
        {"name": "a" * 65},
        {"risk_tier": 3},
        {"parameters": {"type": "string"}},
        {"parameters": {"type": "object", "required": "path"}},
    ],
)
def test_invalid_specs_are_rejected(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        _spec(**overrides)
