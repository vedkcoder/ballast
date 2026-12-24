<p align="center">
  <img src="assets/logo.png" alt="Ballast logo: an anchor between two braces" width="200">
</p>

# Ballast

A self-hosted coding agent harness built for **small open-source models** (served locally through any OpenAI-compatible endpoint such as vLLM, llama.cpp, Ollama or LM Studio) with **escalation to SOTA providers** (Anthropic, OpenAI) when a task needs it.

Frontier coding tools assume big context windows and tight model co-design; small models fail in predictable ways—malformed tool calls, silent truncation loops, lost goals across compaction, and sloppy edits. Ballast shifts structural work into the runtime (bounded code indexing, deterministic I/O, loop circuit breakers, post-edit verification) and spends frontier tokens only where they pay off.

> **Status: early development.** The architecture is planned and the engineering foundation (tests, linting, type checking, CI) is in place, but most modules are scaffolding that raises `NotImplementedError`. `python main.py "task"` does not run an agent yet. Everything under [Planned features](#planned-features) is the roadmap, not current behaviour. Progress is tracked task by task in [reference_docs/task-breakdown.md](reference_docs/task-breakdown.md).

The earlier LangGraph flow is **superseded** by a custom loop; see the [package layout note](reference_docs/architecture.md) for which existing code is legacy.

---

## Why Ballast (positioning & trade-offs)

- **Versus Hermes Agent & DeepSeek Harness:** Hermes centers on persistent personal-assistant workflows, channels, schedules, and RL trajectories; DeepSeek Harness centers on a broad Cordis plugin/UI meta-framework. Ballast narrows to single-repo/worktree coding, explicit anti-truncation and file-formatting invariants, circuit breakers, and A/B eval-gated extensions.
- **Theoretical stance vs. Claude Code & Codex CLI:** Ballast does not try to out-scale frontier CLI products on raw reasoning, multi-hour autonomy, or hosted integrations. Its wedge is **model-agnosticism, per-run budget/turn guardrails, and small-context efficiency**—making local or cheap models viable without forcing a third-party gateway.
- **Honest limits:** AST- and import-based indexing has blind spots (dynamic dispatch, monkey-patching, cross-file inheritance) until optional LSP support lands, and shipping a lean core means skipping built-in messaging bots or desktop/creator suites.

---

## Design principles

From the [SRS](<reference_docs/Software Requirements Specification Open-Source Agentic Harness.pdf>) and the [implementation plan](reference_docs/implementation-order.md):

1. **Runtime and model are separate.** Swapping a local model for a SOTA model never touches the loop, the tools or the event pipeline.
2. **Safe by default.** Paths are confined to the workspace, commands run as argument arrays (no shell unless explicitly allowed by policy), and risky actions need approval or a sandbox.
3. **Exact data handling.** UTF-8, newline style and indentation are preserved byte for byte; truncated output always says what was cut.
4. **Small kernel, optional extensions.** The core is small and unit-testable; everything else loads lazily through typed lifecycle hooks.
5. **Measured, not assumed.** An eval harness decides which features stay, per model profile.

---

## Architecture

## Architecture

```
                 CLI / API  (API is an optional extension)
                          │
┌─────────────────────────▼──────────────────────────────────────────┐
│ Core runtime (custom loop, no LangGraph)                           │
│                                                                    │
│  Budget ─► State machine: Observe → Plan → Act → Evaluate → repeat │
│  (turns, time, tokens, cost; explicit termination status)          │
│                                                                    │
│  Model layer            Tool dispatcher          Reliability       │
│  ├ model profiles       ├ JSON-schema checks     ├ loop guard      │
│  ├ OpenAI-compatible    ├ typed ToolResult       ├ post-edit lint/ │
│  │  adapter             │  (exit code, cwd,      │  AST checks     │
│  ├ Anthropic adapter    │   duration, truncation)├ pre-assembled   │
│  ├ tool-call repair     └ risk tiers + approvals │  context        │
│  └ escalation router                                               │
│                                                                    │
│  Safety                 Context                  Event log         │
│  ├ workspace confine    ├ head+tail truncation   ├ append-only     │
│  ├ argv-style commands  ├ working-memory         │  JSONL          │
│  └ sandbox backends     │  artifact              ├ resume / fork   │
│    (local, Docker, …)   └ deterministic          └ run records     │
│                           compaction                for evals       │
└─────────────────────────┬──────────────────────────────────────────┘
                          │ typed lifecycle hooks (lazy, opt-in)
     ┌──────────┬─────────┴────┬──────────────┬───────────┬─────────┐
 Codegraph   Docs / RAG   Sub-agents &    Prompt       MCP / LSP   API
 (code index)             DAG coordinator caching
```

Lifecycle hooks: `on_session_start`, `before_model_call`, `before_tool_exec`, `after_tool_exec`, `on_compact`, `on_session_end`.

---

## Roadmap

| Phase | What it delivers | Status |
|---|---|---|
| 0. Hygiene | Tests, ruff, mypy, pre-commit, CI, project rules | Done |
| 1. Core loop and safe primitives | State machine, budgets, schema-validated dispatch, workspace-confined file tools, argv-based `run_command` with streaming bounded capture | In progress |
| 2. Profiles and tool-call reliability | Model profiles, OpenAI-compatible and Anthropic adapters, tool-call extraction and repair, constrained decoding, loop guard, post-edit verification, pre-assembled context | Planned |
| 3. Eval harness | Task suite and fixtures, runner, per-profile reports, baselines for one small and one SOTA model | Planned |
| 4. Event log and context | JSONL log, resume and fork, structured truncation, working-memory artifact, deterministic compaction | Planned |
| 5. Permissions and escalation | Risk tiers 0/1/2, approvals, sandbox backends, escalation router, planner/executor, `ask_expert`, playbooks, best-of-N | Planned |
| 6. Hooks and sub-agents | Typed lifecycle hooks, extension loader, lazy capability loading, isolated sub-agents | Planned |
| 7+. Extensions | Codegraph, prompt library and modes, prefix caching, docs/RAG, DAG coordinator, MCP/LSP, API, trajectory export and distillation | Planned, each gated on eval results |

---

## Planned features

### Small-model support
- **Model profiles** describe each model: context size, native tool-call support, preferred edit format, maximum tool count, sampling settings. The harness adapts to the profile instead of assuming a frontier model.
- **Tool-call repair:** tool calls are parsed from text when native calls are unreliable, checked against the tool's JSON schema, and bounded retries return a corrective message instead of ending the run. Schema-constrained decoding is used where the server supports it.
- **Pre-assembled context:** when a task names a failing test, file or symbol, the harness fetches the test, traceback and related source before the model's first turn.

### Closing the gap to frontier models
- **Planner/executor:** a SOTA model writes the plan once, and the small model executes one narrow step at a time with a fresh, small context.
- **Escalation:** the small model is the default. Loop-guard trips, repeated verification failures or high repair counts escalate to a SOTA provider under a per-run cost budget. An `ask_expert` tool lets the small model ask for guidance within a hard budget.
- **Best-of-N:** sample several candidate patches from the small model and keep the one that passes the deterministic checks (tests, build, type check).
- **Playbooks:** reusable procedures written once by a frontier model and loaded by later small-model runs.

### Safety and reliability
- **Workspace confinement** for every path, including symlink escapes.
- **Argument-array command execution** with real-time streaming, a bounded capture buffer, and an exit code, duration, cwd and environment recorded for every command.
- **Risk tiers:** Tier 0 read-only (auto-approved), Tier 1 reversible workspace edits and local checks, Tier 2 irreversible, privileged or network actions (approval or sandbox). Approval policy is separate from sandbox choice.
- **Swappable sandbox backends:** restricted local by default, Docker/OCI, later microVM.
- **Loop guard** trips a circuit breaker when the same call fails the same way repeatedly.
- **Post-edit verification** runs syntax/AST checks after every write or edit and feeds failures straight back to the model.

### Context and memory
- **Structured truncation:** every oversized result reports total size, returned range and `has_more`, and keeps both the head and the tail (stack traces and exit codes survive).
- **Working-memory artifact:** goals, modified files, unresolved bugs and constraints are extracted into a structured state that is reinjected after compaction, so multi-step work does not lose its goal.
- **Deterministic compaction** sized to each profile's context window; LLM summarization stays optional.

### Event log, resume and evals
- **Append-only JSONL event log** of model output, tool calls, results, exit codes, latency and token usage. Resume and fork derive from it, and so do tracing and API streaming.
- **Run records** (profile, prompt version, escalation events, verification outcome) feed the eval harness and, later, trajectory export for fine-tuning.
- **Eval harness:** a task suite with deterministic checks, run per model profile, reporting pass rate, turns, tokens and cost per solved task.

### Codegraph (code index)
A SQLite plus tree-sitter index of definitions, imports and references, designed to replace grep-and-read for small models. Staged delivery:

| Stage | Adds |
|---|---|
| G0 | Map `path:line` to its enclosing function or class (feeds pre-assembled context) |
| G1 | Scanner, store, Python definitions and imports; `outline`, `symbol`, file-level `impact` |
| G2 | References and calls with confidence levels; callers; symbol-level `impact`; test mapping |
| G3 | PageRank-ranked `repo_map` that fits a token budget |
| G4 | TypeScript/JavaScript, Go, Rust; optional LSP backend |

Details: [reference_docs/codegraph-design.md](reference_docs/codegraph-design.md).

### Optional extensions
Loaded lazily through lifecycle hooks, each added only if evals show a gain: prompt library and modes (plan mode restricted to Tier 0), prefix caching, docs/RAG ingestion, DAG coordinator with isolated sub-agents, MCP and LSP, an HTTP API with SSE streaming built on the event log, and trajectory export for distillation.

---

## Planned interface (sketch, may change)

The baseline model-facing tool set is deliberately small, because small models degrade with many tools:

| Tool | Purpose |
|---|---|
| `read_file` | Full or line-ranged UTF-8 read with truncation metadata |
| `write_file`, `edit_file` | Whitespace- and newline-preserving writes; unique-match search/replace edits |
| `run_command` | Argument-array execution, streamed and bounded |
| `glob_files`, `grep_files`, `tree` | Bounded workspace search and listing |
| `repo_map`, `symbol`, `outline`, `impact` | Code index queries (codegraph extension) |

CLI flags planned for Phase 2 and later: `--profile`, `--endpoint`, `--max-turns`, `--timeout`, `--budget`, plus mode, session (resume/fork), sandbox backend and approval-preset selection. The exact surface is defined by the tasks in the breakdown, and unsafe options are not exposed as casual flags.

---

## Project layout (current)

```
ballast/
├── .github/workflows/ci.yml  # CI: ruff, mypy, pytest with coverage
├── .pre-commit-config.yaml   # Local commit gates (same checks as CI)
├── CLAUDE.md                 # Project rules for anyone using Claude here
├── api/                      # FastAPI HTTP layer (scaffold)
├── assets/                   # Logo
├── deploy/                   # Dockerfile, docker-compose, env.example
├── harness/
│   ├── core/                 # Core types, budget, workspace, tool specs, settings, LLM factory, exceptions, persistence stubs
│   ├── tools/                # Tool registry + tool stubs
│   ├── hooks/ guardrails/    # Hook registry, guardrail engine
│   ├── sandbox/ hitl/        # Execution isolation, human review (stubs)
│   ├── context/ cache/       # Context management, prompt caching (stubs)
│   ├── coordinator/          # DAG multi-agent orchestration (stubs)
│   ├── codegraph/ docs/      # Code index, document ingestion (stubs)
│   ├── modes/ prompts/       # Agent modes, prompt library (stubs)
│   └── runtime.py            # Entry point for a run (not implemented)
├── reference_docs/           # The plan: SRS, implementation order, task breakdown, codegraph design, package layout
├── tests/                    # unit/ integration/ regression/ smoke/
├── settings.json             # Coordinator + worker model config
└── main.py                   # CLI entry point
```

Some scaffold modules are known to be broken and are tracked in `tests/smoke/test_imports.py` and the mypy baseline in `pyproject.toml`; they are replaced by the tasks that rebuild them.

---

## Development

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync                                        # install project + dev tools
pip install pre-commit && pre-commit install   # once per clone

uv run pytest                                  # full test suite with coverage
uv run pytest -m smoke                         # fast sanity checks only
uv run ruff check . && uv run ruff format --check .
uv run mypy harness api main.py tests
```

**Install options.** The core install is light. Optional capabilities are extras:

| Extra | Adds |
|---|---|
| `api` | FastAPI, uvicorn, SSE (HTTP API) |
| `sandbox` | Docker SDK (Docker sandbox backend) |
| `docs` | ChromaDB, PDF and Word loaders (document ingestion / RAG) |
| `web` | Web search |
| `tracing` | Langfuse |
| `all` | Everything above |

```bash
pip install -e .            # core only
pip install -e ".[api]"     # core + HTTP API
pip install -e ".[all]"     # everything (uv sync already installs all extras plus dev tools)
```

**Tests.** Every change comes with tests in the folder for its kind (the folder sets the pytest marker):

| Kind | Folder | Purpose |
|---|---|---|
| Unit | `tests/unit/` | One module in isolation, including failure modes |
| Integration | `tests/integration/` | Several real components together |
| Regression | `tests/regression/` | Pins a fixed bug so it cannot return |
| Smoke | `tests/smoke/` | Fast end-to-end sanity checks |

Tests never use the network or real LLM calls.

**Quality gates.** Pre-commit runs ruff (lint and format), mypy, pytest with a minimum of 75% coverage, and basic file checks on every commit. CI runs the same checks on pull requests to `dev`, and runs the workspace path tests on Windows as well. Do not bypass the hooks.

**Workflow.** One task per branch (`task/<ID>-<slug>`) and one pull request into `dev`. After each task, update its status in [reference_docs/task-breakdown.md](reference_docs/task-breakdown.md). The full rules, including that the architecture plan cannot change without the project owner's approval, are in [CLAUDE.md](CLAUDE.md).

---

## Reference documents

- [reference_docs/implementation-order.md](reference_docs/implementation-order.md): phases and design decisions
- [reference_docs/architecture.md](reference_docs/architecture.md): package layout and legacy stubs
- [reference_docs/task-breakdown.md](reference_docs/task-breakdown.md): tasks, dependencies and status
- [reference_docs/codegraph-design.md](reference_docs/codegraph-design.md): code index design
- [Software Requirements Specification](<reference_docs/Software Requirements Specification Open-Source Agentic Harness.pdf>): the SRS

