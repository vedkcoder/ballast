# Package Layout

Where new code goes, and which existing code is a legacy stub. This note summarises [implementation-order.md](implementation-order.md) and [task-breakdown.md](task-breakdown.md); if they disagree with it, they win.

> **The LangGraph flow is superseded.** The engine is a custom micro-kernel loop in `harness/core/`. LangGraph is not used in the loop, tools or event log; LangChain may remain only inside a provider adapter, if at all. The LangGraph and LangChain code still in the tree is legacy: do not build on it.

## Core and extensions

- **Core** is the loop, budgets, types, tool dispatch, workspace confinement and the model client. It is small and testable with a scripted model and no network.
- **Extensions** (codegraph, docs/RAG, DAG coordinator, caching, API, MCP) are optional, load lazily and attach through typed lifecycle hooks.
- **Core never imports an extension.**

The loop, tool dispatch, workspace and model client do not exist yet. Phase 1 adds them.

## Existing code

"Stub" means some or all functions raise `NotImplementedError`. Stubs stay in place until the listed task replaces or ports them.

### Entry points and core

| Path | Today | Task |
|---|---|---|
| `main.py` | CLI flags for the old flow; a run does not work, and `--list-prompts` crashes | P1-14, P2-14 |
| `harness/runtime.py` | LangGraph stub | P1-14 |
| `harness/core/llm.py` | LangChain factory with a model allowlist; does not import | P2-04 |
| `harness/core/config.py` | Settings and context-window table | P2-05 |
| `harness/core/exceptions/` | LLM exceptions, kept | P2-04 |
| `harness/core/exception_handler.py` | Does not import | none yet |
| `harness/core/persistence.py` | Stub | P4-02 |
| `harness/core/tracing.py` | Stub | P4-12 |

### Tools, safety and context

| Path | Today | Task |
|---|---|---|
| `harness/tools/` | LangChain tool stubs and a working registry | P1-09 to P1-12 cover file and command tools; web, git, memory and agent tools have none yet |
| `harness/hooks/` | Working registry, stub built-in hooks | P6-02, P6-03 |
| `harness/guardrails/` | Working engine, stub rules | P5-01 adds risk tiers here |
| `harness/sandbox/` | Interface and Docker stub | P5-04, P5-05 |
| `harness/hitl/` | Stub | P5-07 |
| `harness/context/` | LangChain-based stubs | P4-07 to P4-11 |

### Extensions

| Path | Today | Task |
|---|---|---|
| `harness/codegraph/` | Stubs | CG-02 onward |
| `harness/prompts/`, `harness/modes/` | Stubs and prompt files | EX-01 |
| `harness/cache/` | Stubs | EX-02 |
| `harness/docs/` | Stubs | EX-03 |
| `harness/coordinator/`, `settings.json` | Stubs; settings loading works | EX-04 |
| `api/` | FastAPI scaffold over the old flow | EX-06 |
| `deploy/` | Docker scaffold | EX-07 |

LangGraph and LangChain are still core dependencies in `pyproject.toml`. No task removes them yet.
