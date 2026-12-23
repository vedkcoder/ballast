"""Confine file paths to one directory."""

from __future__ import annotations

import os
from pathlib import Path, PureWindowsPath


class WorkspaceError(Exception):
    """A path cannot be used inside the workspace."""


class Workspace:
    """A directory that paths must stay inside.

    resolve() checks a path at the time of the call. It does not protect against
    another process swapping in a symlink before the path is used.

    Args:
        root: Existing directory. Symlinks in it are followed once, here.

    Raises:
        WorkspaceError: If root is not an existing directory.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root).resolve()
        if not self.root.is_dir():
            raise WorkspaceError(f"workspace root is not a directory: {root}")

    def resolve(self, path: str | os.PathLike[str]) -> Path:
        """Return the real absolute path that `path` refers to.

        Relative paths start at the root. The target does not have to exist.

        Raises:
            WorkspaceError: If the path is empty or invalid, or leads outside
                the root.
        """
        text = os.fspath(path)
        if not text:
            raise WorkspaceError("path is empty")
        if "\0" in text:  # Windows resolve() lets this through
            raise WorkspaceError(f"path contains a null byte: {text!r}")
        if os.name != "nt" and _is_windows_escape(text):
            raise WorkspaceError(f"path is outside the workspace: {text}")
        try:
            resolved = (self.root / text).resolve()
        except (OSError, ValueError, RuntimeError) as exc:
            raise WorkspaceError(f"invalid path {text!r}: {exc}") from exc
        if not resolved.is_relative_to(self.root):
            raise WorkspaceError(f"path is outside the workspace: {text}")
        return resolved


def _is_windows_escape(text: str) -> bool:
    """Whether Windows would read `text` as absolute or as climbing upwards.

    POSIX treats a backslash as part of a file name, so without this check
    such a path would silently become an odd file inside the root.
    """
    windows = PureWindowsPath(text)
    return (
        windows.is_absolute()
        and not text.startswith("/")
        or text.startswith("\\")
        or ("\\" in text and ".." in windows.parts)
    )
