from __future__ import annotations

import importlib
from pathlib import Path

import pytest

# The package exports an instance called `repository`, which hides the submodule.
repository_module = importlib.import_module("harness.prompts.repository")


@pytest.fixture
def dirs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    builtin, user = tmp_path / "builtin", tmp_path / "user"
    monkeypatch.setattr(repository_module, "BUILTIN_DIR", builtin)
    monkeypatch.setattr(repository_module, "USER_DIR", user)
    return builtin, user


def test_list_merges_sorts_and_deduplicates(dirs: tuple[Path, Path]) -> None:
    builtin, user = dirs
    for directory, names in ((builtin, ["b.md", "a.md"]), (user, ["a.md", "c.md"])):
        directory.mkdir()
        for name in names:
            (directory / name).write_text("x", encoding="utf-8")

    assert repository_module.PromptRepository().list() == ["a", "b", "c"]


def test_list_ignores_non_markdown_files(dirs: tuple[Path, Path]) -> None:
    builtin, _ = dirs
    builtin.mkdir()
    (builtin / "notes.txt").write_text("x", encoding="utf-8")

    assert repository_module.PromptRepository().list() == []


def test_list_is_empty_when_directories_are_missing(dirs: tuple[Path, Path]) -> None:
    assert repository_module.PromptRepository().list() == []
