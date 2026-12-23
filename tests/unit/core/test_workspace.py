from __future__ import annotations

import os
from pathlib import Path

import pytest

from harness.core.workspace import Workspace, WorkspaceError


@pytest.fixture
def root(tmp_path: Path) -> Path:
    path = tmp_path / "root"
    (path / "src").mkdir(parents=True)
    (path / "src" / "a.py").write_text("x", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret").write_text("s", encoding="utf-8")
    return path


def _link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlinks are not available")


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (".", ""),
        ("src/a.py", "src/a.py"),
        ("src/../src/a.py", "src/a.py"),
        ("new/dir/file.txt", "new/dir/file.txt"),
    ],
)
def test_paths_inside_the_root(root: Path, path: str, expected: str) -> None:
    assert Workspace(root).resolve(path) == root.resolve() / expected


def test_absolute_path_inside_the_root(root: Path) -> None:
    target = root.resolve() / "src" / "a.py"
    assert Workspace(root).resolve(target) == target


@pytest.mark.parametrize(
    "path",
    [
        "..",
        "../outside/secret",
        "src/../../outside",
        "/etc/passwd",
        "..\\outside\\secret",
        "src\\..\\..\\outside",
        "C:\\Windows\\win.ini",
        "C:/Windows/win.ini",
        "\\Windows",
        "\\\\server\\share\\file",
    ],
)
def test_paths_outside_the_root_are_rejected(root: Path, path: str) -> None:
    with pytest.raises(WorkspaceError):
        Workspace(root).resolve(path)


def test_sibling_with_the_same_prefix_is_rejected(root: Path) -> None:
    sibling = root.parent / "root-other"
    sibling.mkdir()
    with pytest.raises(WorkspaceError):
        Workspace(root).resolve(sibling)


@pytest.mark.parametrize("path", ["", "a\0b"])
def test_invalid_paths_are_rejected(root: Path, path: str) -> None:
    with pytest.raises(WorkspaceError):
        Workspace(root).resolve(path)


@pytest.mark.parametrize(
    "path", ["out/secret", "out/new-file", "missing/../out/secret"]
)
def test_symlink_escape_is_rejected(root: Path, path: str) -> None:
    _link(root / "out", root.parent / "outside")
    with pytest.raises(WorkspaceError):
        Workspace(root).resolve(path)


def test_dotdot_after_a_symlink_follows_the_platform(root: Path) -> None:
    """POSIX follows the link before "..", Windows cancels "out/.." first."""
    _link(root / "out", root.parent / "outside")
    if os.name == "nt":
        assert Workspace(root).resolve("out/../x") == root.resolve() / "x"
    else:
        with pytest.raises(WorkspaceError):
            Workspace(root).resolve("out/../x")


def test_dangling_symlink_pointing_outside_is_rejected(root: Path) -> None:
    _link(root / "dangling", root.parent / "outside" / "not-there")
    with pytest.raises(WorkspaceError):
        Workspace(root).resolve("dangling")


def test_symlink_loop_does_not_hide_an_escape(root: Path) -> None:
    _link(root / "loop", Path("loop"))
    _link(root / "out", root.parent / "outside")
    with pytest.raises(WorkspaceError):
        Workspace(root).resolve("loop/../out/secret")


def test_symlink_staying_inside_is_followed(root: Path) -> None:
    _link(root / "alias", root / "src")
    assert Workspace(root).resolve("alias/a.py") == root.resolve() / "src" / "a.py"


def test_root_reached_through_a_symlink(root: Path) -> None:
    alias = root.parent / "alias-root"
    _link(alias, root)
    assert Workspace(alias).resolve("src/a.py") == root.resolve() / "src" / "a.py"


@pytest.mark.parametrize("name", ["missing", "src/a.py"])
def test_root_must_be_a_directory(root: Path, name: str) -> None:
    with pytest.raises(WorkspaceError):
        Workspace(root / name)
