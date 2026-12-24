"""Smoke: the core install stays light and optional packages live in extras (P0-03)."""

from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

EXTRAS = {"api", "sandbox", "docs", "web", "tracing"}
# Packages that must never be required by the core install.
OPTIONAL_PACKAGES = {
    "fastapi",
    "uvicorn",
    "sse-starlette",
    "docker",
    "chromadb",
    "pypdf",
    "python-docx",
    "duckduckgo-search",
    "langfuse",
    "langchain-community",
    "ruff",
}


def _name(requirement: str) -> str:
    for sep in ("[", ">", "<", "=", "~", "!", ";", " "):
        requirement = requirement.split(sep)[0]
    return requirement.strip().lower()


def test_core_dependencies_exclude_optional_packages() -> None:
    core = {_name(r) for r in PYPROJECT["project"]["dependencies"]}
    assert core.isdisjoint(OPTIONAL_PACKAGES), core & OPTIONAL_PACKAGES


def test_every_extra_exists_and_all_covers_them() -> None:
    extras = PYPROJECT["project"]["optional-dependencies"]
    assert EXTRAS <= extras.keys()
    all_spec = " ".join(extras["all"])
    for name in EXTRAS:
        assert name in all_spec


def test_each_optional_package_is_in_exactly_one_extra() -> None:
    extras = PYPROJECT["project"]["optional-dependencies"]
    seen: dict[str, str] = {}
    for extra, reqs in extras.items():
        if extra == "all":
            continue
        for req in reqs:
            pkg = _name(req)
            assert pkg not in seen, f"{pkg} is in both {seen[pkg]} and {extra}"
            seen[pkg] = extra
    assert (OPTIONAL_PACKAGES - {"ruff"}) <= seen.keys()


def test_dev_group_installs_all_extras_and_ruff() -> None:
    dev = " ".join(PYPROJECT["dependency-groups"]["dev"])
    assert "ballast[all]" in dev
    assert "ruff" in dev


@pytest.mark.timeout(120)
def test_importing_core_does_not_import_optional_packages() -> None:
    code = (
        "import sys, harness, harness.tools, harness.hooks, harness.guardrails, "
        "harness.core.config\n"
        "bad = [m for m in ('fastapi', 'uvicorn', 'sse_starlette', 'docker', "
        "'chromadb', 'pypdf', 'docx', 'duckduckgo_search', 'langfuse') "
        "if m in sys.modules]\n"
        "assert not bad, bad\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT
    )
    assert result.returncode == 0, result.stderr
