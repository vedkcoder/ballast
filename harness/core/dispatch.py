"""Tool definitions and argument validation."""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry

from harness.core.types import ToolResult

VALIDATION_ERROR = "validation_error"

_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
_MAX_ERRORS = 5
_MAX_MESSAGE = 200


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
