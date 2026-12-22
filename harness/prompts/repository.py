from __future__ import annotations

from pathlib import Path

BUILTIN_DIR = Path(__file__).parent / "library"
USER_DIR = Path.home() / ".coding-harness" / "prompts"


class PromptRepository:
    def __init__(self) -> None:
        self._templates: dict[str, str] = {}

    def _load(self, directory: Path) -> None:
        raise NotImplementedError("_load is not implemented yet")

    def get(self, name: str) -> str:
        """Return template by name. Raises KeyError if not found."""
        raise NotImplementedError("get is not implemented yet")

    def list(self) -> list[str]:
        """Return the sorted names of built-in and user templates, without duplicates."""
        return sorted(
            {path.stem for d in (BUILTIN_DIR, USER_DIR) for path in d.glob("*.md")}
        )

    def save(self, name: str, content: str) -> Path:
        raise NotImplementedError("save is not implemented yet")


repository = PromptRepository()
