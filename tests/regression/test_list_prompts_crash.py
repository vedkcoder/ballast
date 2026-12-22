"""`main.py --list-prompts` crashed: PromptRepository.list raised NotImplementedError."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

import pytest

import main

# The package exports an instance called `repository`, which hides the submodule.
repository_module = importlib.import_module("harness.prompts.repository")


def test_list_prompts_prints_builtin_templates(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(repository_module, "USER_DIR", tmp_path / "missing")
    monkeypatch.setattr(sys, "argv", ["coding-harness", "--list-prompts"])

    main.main()

    assert capsys.readouterr().out.split() == [
        "code_reviewer",
        "coding_agent",
        "researcher",
    ]
