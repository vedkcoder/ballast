# Task Breakdown

Phases and tasks derived from [implementation-order.md](implementation-order.md) and [codegraph-design.md](codegraph-design.md). Each task is one branch and one pull request into `dev`.

## Working rules

- **Branch:** `task/<ID>-<slug>` from the latest `dev` (for example `task/P1-03-budget`). One task per branch, one pull request per task, merged to `dev` when green.
- **Size:** a task should be reviewable in one sitting, roughly a day of work or less. If it grows, split it and add the new IDs here.
- **Definition of done (every task):**
  1. `ruff check` and `ruff format --check` pass.
  2. New code has unit tests; `pytest` passes with no network and no real LLM calls.
  3. Public types and function contracts have docstrings; failure modes are covered by tests.
  4. `dev` still imports and runs (`python main.py --list-prompts` does not crash). Unimplemented stubs elsewhere may still raise `NotImplementedError`.
  5. This file is updated in the same pull request: the task's status marker, plus any split or added tasks, changed dependencies or approved deviations. A task is not done until this is updated (see `CLAUDE.md`).
- **Order:** tasks list their dependencies. A task can be merged once its dependencies are in `dev`. Tasks marked `parallel` have no dependency on their neighbours.
- **Status markers:** `[ ]` not started, `[~]` in progress, `[x]` merged.
- **Existing code:** the current scaffold (LLM factory, config, exceptions, registries, stubs) stays in place. New engine code goes in new modules; stubs are replaced when their phase arrives, and `harness/runtime.py` is rewired in P1-12.
- **Gate:** from Phase 4 onward, a task that adds a capability needs eval numbers from Phase 3 showing no regression, and for optional extensions, a gain.

---

## Phase 0 — Project Hygiene

Goal: tests, linting and a decision on the old LangGraph path, so later tasks have a floor to stand on.

- [x] **P0-01 — Test tooling.** Add `pytest` (and `pytest-timeout`) as dev dependencies, create `tests/` with a trivial passing test and `conftest.py`, add `[tool.pytest.ini_options]` to `pyproject.toml`. Done when: `pytest` runs green. Deps: none.
- [x] **P0-02 — CI.** A workflow that runs ruff and pytest on pull requests to `dev`. Done when: a pull request shows both checks. Deps: P0-01. Verified on pull requests #2 and #3 (lint, type check and tests passed).
- [x] **P0-03 — Dependency split.** Move heavy and optional dependencies (`chromadb`, `docker`, `fastapi`, `uvicorn`, `sse-starlette`, `duckduckgo-search`, `pypdf`, `python-docx`, `langfuse`) into optional extras; keep the core install light. Done when: `pip install -e .` installs only core dependencies and the extras install works. Deps: none. `parallel`
- [x] **P0-04 — Package layout note.** Add `reference_docs/architecture.md` describing the new core/extension split and which existing directories are legacy stubs until their phase. Done when: README links to it and flags the LangGraph flow as superseded. Deps: none. `parallel` Path changed from `docs/` (git-ignored) and the untracked `runtime.md` link dropped; approved by vedkcoder, 2026-12-22.
- [x] **P0-05 — Rename to Ballast.** Rename the product, distribution and CLI command from `coding-harness` to `ballast`; the `harness/` package keeps its name. Done when: no `coding-harness` name remains in code or packaging and the tests pass. Deps: none. Added and approved by vedkcoder, 2026-12-23.
- [x] **P0-06 — Project logo.** Add `assets/logo.png` and show it in the README. Done when: the README displays the logo and the file passes the large-file hook. Deps: P0-05. Added and approved by vedkcoder, 2026-12-24.

---

## Phase 1 — Core Loop and Safe Primitives

Goal: a deterministic, unit-tested engine driven by a scripted fake model. No network. SRS CORE-01 to 08.

- [x] **P1-01 — Core types.** `harness/core/types.py`: `ToolResult` (ok, output, error, exit_code, duration_ms, cwd, env_overrides, truncation), `TerminationStatus` enum, `TurnState` enum, `Page`/`Truncation` (total, returned_range, has_more). Done when: types are frozen dataclasses or pydantic models with JSON round-trip tests. Deps: P0-01. SRS: CORE-01/02/05, GAP-01.
- [x] **P1-02 — Budget.** `harness/core/budget.py`: max_turns, step timeout, wall-clock, token and cost caps; `check()` returns a `TerminationStatus` or none; injectable clock for tests. Done when: each boundary produces the right status in tests. Deps: P1-01. SRS: CORE-02.
- [x] **P1-03 — Workspace.** `harness/core/workspace.py`: `Workspace(root).resolve(path)` using `Path.resolve()`; rejects paths outside the root, including `..`, absolute paths and symlink escapes. Done when: traversal and symlink tests pass on Windows and POSIX path styles. Deps: P1-01. SRS: CORE-08. `parallel` Tests run on Linux and, in a separate CI job, on Windows.
- [x] **P1-04 — Tool definition and schema validation.** `harness/core/dispatch.py`: `ToolSpec` (name, description, JSON Schema, handler, risk tier placeholder); `validate_args()` returns `ToolResult(ok=False, error="validation_error", ...)` on failure. Done when: bad arguments never reach the handler and never raise. Deps: P1-01. SRS: CORE-03.
- [ ] **P1-05 — Dispatcher.** Extend `dispatch.py`: look up tool, validate, run handler with timeout, catch exceptions into `ToolResult(ok=False, error="tool_error")`. Done when: unknown tool, validation failure, handler exception and timeout each return a structured result. Deps: P1-04, P1-02.
- [x] **P1-06 — Model client protocol and fake model.** `harness/core/model.py`: `ModelClient` protocol (messages and tool specs in, assistant message with tool calls and usage out); `ScriptedModel` for tests. Done when: a scripted conversation can be replayed deterministically. Deps: P1-01, P1-04. P1-04 added as a dependency because the protocol takes `ToolSpec`, which P1-04 defines.
- [ ] **P1-07 — State machine.** `harness/core/loop.py`: transitions OBSERVE → PLAN → ACT → EVALUATE → repeat/stop, with an out-of-order guard that raises on illegal transitions. Done when: transition table tests, including every illegal transition. Deps: P1-01. SRS: CORE-01.
- [ ] **P1-08 — Loop integration.** Wire budget, dispatcher and `ModelClient` into the loop; returns `(TerminationStatus, transcript)`. Done when: a scripted run completes, hits `max_turns_reached`, hits `timeout`, and ends on `error`; budget is checked before every step. Deps: P1-02, P1-05, P1-06, P1-07.
- [ ] **P1-09 — `read_file`.** `harness/tools/files/read.py`: workspace-confined, explicit `encoding="utf-8"`, full read for small files, `start_line`/`end_line` for large ones, `Truncation` metadata. Done when: ranged reads, EOF, binary rejection and non-UTF-8 error tests pass. Deps: P1-03, P1-04. SRS: CORE-06, GAP-01.
- [ ] **P1-10 — `write_file` and `edit_file`.** Preserve leading whitespace and original newline style (LF vs CRLF), no `.strip()` on code buffers, `edit_file` requires a unique match. Done when: CRLF, tab, trailing-newline and non-unique-match round-trip tests pass. Deps: P1-03, P1-04. SRS: CORE-07. `parallel` with P1-09.
- [ ] **P1-11 — `glob_files`, `grep_files`, `tree`.** Workspace-confined, bounded output with `Page` metadata. Done when: results are capped and report `has_more`. Deps: P1-03, P1-04. `parallel`
- [ ] **P1-12 — `run_command`.** `harness/tools/run_command.py`: argv-array execution, no shell by default, shell mode needs an explicit flag that must pass a policy check, workspace-confined cwd, env overrides recorded. Done when: argument injection tests prove metacharacters are inert in default mode. Deps: P1-03, P1-04. SRS: CORE-04.
- [ ] **P1-13 — Streaming bounded capture.** Extend `run_command`: stream stdout/stderr through a callback, bounded in-memory capture, record exit code, duration, cwd, env overrides, kill on timeout (process tree on Windows and POSIX). Done when: a command producing huge output stays within the bound; a hung command is killed. Deps: P1-12. SRS: CORE-05.
- [ ] **P1-14 — Engine entry point.** Rewire `harness/runtime.py` `run()` to the new loop (no LangGraph), keeping its signature; register the Phase 1 tool set; `main.py` runs end to end with the scripted model under `--dry-run`. Done when: an end-to-end scripted test writes a file and runs a command inside a temp workspace. Deps: P1-08, P1-09, P1-10, P1-12.
- [ ] **P1-15 — Phase 1 exit test.** Integration test matching the SRS exit criteria: reads and writes files, runs isolated commands, halts on timeout and turn limits. Done when: it passes in CI. Deps: P1-14, P1-13, P1-11.

---

## Phase 2 — Model Profiles, Providers and Tool-Call Reliability

Goal: the same loop drives a local small model and a SOTA model; malformed output is repaired. SRS GAP-08, GAP-09 and small-model reliability.

- [ ] **P2-01 — `ModelProfile`.** `harness/core/profiles.py`: context size, native tool-call support, edit format, max tool count, sampling parameters, prompt style; YAML loader and validation; sample profiles in `profiles/`. Done when: invalid profiles produce clear errors. Deps: P1-06.
- [ ] **P2-02 — OpenAI-compatible adapter.** `harness/core/providers/openai_compat.py`: implements `ModelClient` over any `base_url` (vLLM, llama.cpp, Ollama, LM Studio, OpenAI); maps usage and tool calls. Done when: tested against a local mock HTTP server. Deps: P1-06, P2-01. `parallel` with P2-03.
- [ ] **P2-03 — Anthropic adapter.** `harness/core/providers/anthropic.py`, same contract. Done when: tested against a mocked transport. Deps: P1-06, P2-01. `parallel`
- [ ] **P2-04 — Factory and exceptions.** Replace the allowlist in `harness/core/llm.py` with profile- and endpoint-driven construction; keep existing custom exceptions and add new ones as needed. Done when: unknown provider or profile raises a typed exception; the old allowlist is gone. Deps: P2-02, P2-03.
- [ ] **P2-05 — Config wiring.** Extend `harness/core/config.py` for profile directory, default profile, endpoints and keys; remove the hardcoded `CONTEXT_WINDOWS` table in favour of profiles. Done when: settings load from env and `.env`. Deps: P2-01.
- [ ] **P2-06 — Tool-call extraction.** `harness/core/toolcall.py`: parse tool calls from text (JSON and XML-style) for models without reliable native calls. Done when: a fixture corpus of real-looking malformed outputs parses or fails cleanly. Deps: P1-04.
- [ ] **P2-07 — Tool-call repair loop.** Bounded retries with a corrective message; count repairs in the run record. Done when: a malformed call is repaired in tests and exhausted retries return a structured error. Deps: P2-06, P1-08.
- [ ] **P2-08 — Constrained decoding hook.** Optional schema-constrained output for servers that support it (guided JSON or grammar), selected by profile. Done when: the adapter passes the schema when enabled and degrades cleanly when unsupported. Deps: P2-02. `parallel`
- [ ] **P2-09 — Loop guard.** `harness/core/loopguard.py`: detect identical tool arguments with identical error output N times; trip a circuit breaker that halts or forces a replanning step. Done when: trip and no-trip cases covered, N configurable. Deps: P1-08. SRS: GAP-08. `parallel`
- [ ] **P2-10 — Post-edit verification.** `harness/core/verify.py`: after write/edit, run a Python syntax/AST check (extensible per language) and return failures to the model as a structured result. Done when: a syntax-breaking edit is reported before the next step. Deps: P1-10. SRS: GAP-09. `parallel`
- [ ] **P2-11 — Enclosing-symbol lookup (G0).** `harness/context/enclosing.py`: `path:line` to function/class using stdlib `ast`, with a grep fallback for non-Python. Done when: tests on nested classes, decorators and syntax errors pass. Deps: P1-03. Codegraph G0. `parallel`
- [ ] **P2-12 — Pre-assembly.** `harness/context/preassemble.py`: given a task naming a failing test, file or symbol, fetch the test, traceback frames resolved through P2-11, and related source slices before the first model turn; uses `CodeIndex` if present, else the fallback. Done when: tests on sample tracebacks pass. Deps: P2-11, P1-09.
- [ ] **P2-13 — Profile-aware tool filtering.** Limit exposed tools to the profile's max tool count and edit format. Done when: a small profile sees at most its cap. Deps: P2-01, P1-14.
- [ ] **P2-14 — CLI flags.** `main.py`: `--profile`, `--endpoint`, `--max-turns`, `--timeout`, `--budget`; remove flags that referred to the old flow when they conflict. Done when: flags reach the budget and factory. Deps: P2-04, P1-02.
- [ ] **P2-15 — Phase 2 smoke test (manual script).** `scripts/smoke_local.py`: runs a multi-file edit against a locally served model if an endpoint is configured; skipped otherwise. Done when: documented in the README and skipped cleanly in CI. Deps: P2-07, P2-09, P2-10, P2-14.

---

## Phase 3 — Eval Harness

Goal: measure every later change per model profile. Gate for Phases 4 onward.

- [ ] **P3-01 — Task format.** `evals/schema.py`: task definition (repo fixture, prompt, deterministic check, timeout, tags), loader and validator. Done when: invalid tasks are rejected. Deps: P1-01.
- [ ] **P3-02 — Fixture repos.** `evals/fixtures/`: small repos in-tree (or generated) for edit, bugfix-with-failing-test, multi-file refactor, navigation. Done when: each fixture's check fails before and passes after a reference solution. Deps: P3-01. `parallel`
- [ ] **P3-03 — Initial task set.** 15 to 25 tasks over the fixtures with reference solutions. Done when: reference solutions pass all checks. Deps: P3-02.
- [ ] **P3-04 — Runner.** `evals/runner.py`: run a task set against a profile in an isolated temp workspace; record pass/fail, turns, tokens, cost, termination status, loop-guard trips, repair counts, wall time. Done when: runs deterministically with the scripted model. Deps: P3-01, P1-14, P2-14.
- [ ] **P3-05 — Result store and report.** `evals/report.py`: write results as JSONL, compare two runs or profiles in a table, include cost per solved task. Done when: a comparison of two result files renders. Deps: P3-04.
- [ ] **P3-06 — Baselines.** Record baseline results for one small local model and one SOTA model; commit the result summaries. Done when: numbers recorded in `evals/baselines/`. Deps: P3-05, P2-15.
- [ ] **P3-07 — External benchmark adapter (optional).** A subset of SWE-bench Lite or Terminal-Bench behind a flag. Done when: a 5-task subset runs. Deps: P3-04. `parallel`
- [ ] **P3-08 — Eval in CI (smoke).** A scripted-model eval run in CI to catch harness regressions without network. Done when: CI fails if the scripted baseline drops. Deps: P3-04, P0-02.

---

## Phase 4 — Event Log, Resume/Fork and Context Hygiene

Goal: goals survive compaction; no circular re-reads. SRS CORE-09/10, GAP-01/02/03.

- [ ] **P4-01 — Event schema.** `harness/core/events.py`: typed events (session_start, model_delta, tool_call, tool_result, usage, termination, escalation) with versioned schema. Done when: JSON round-trip tests. Deps: P1-01. SRS: CORE-09.
- [ ] **P4-02 — Event log writer.** Replace `harness/core/persistence.py` stubs: append-only JSONL with flush per event, latency and token fields, crash-safe tail handling. Done when: truncated final line is tolerated on read. Deps: P4-01.
- [ ] **P4-03 — Loop emits events.** The loop and dispatcher emit events through a sink interface. Done when: a scripted run produces the expected event sequence. Deps: P4-02, P1-08.
- [ ] **P4-04 — Run record.** Per-run metadata: profile, prompt version, harness version, escalation events, final verification outcome. Done when: written at session end and on error. Deps: P4-03.
- [ ] **P4-05 — Resume.** Rebuild loop state from a log. Done when: resumed run continues identically with the scripted model. Deps: P4-03. SRS: CORE-10.
- [ ] **P4-06 — Fork.** Branch from a historical turn without modifying the original log (new log references the parent and turn). Done when: parent log is byte-identical after a fork. Deps: P4-05.
- [ ] **P4-07 — Structured truncation.** `harness/context/truncate.py`: head-and-tail preservation, omit middle, attach `Truncation` metadata; plug into `run_command` and file tools. Done when: a stack trace at the end of a long log survives. Deps: P1-13, P1-09. SRS: GAP-01, 02.
- [ ] **P4-08 — Token estimation.** Profile-aware token counter with a safe fallback estimate. Done when: estimate within a tolerance on sample text, and never raises. Deps: P2-01. `parallel`
- [ ] **P4-09 — Working-memory artifact.** `harness/context/memory.py`: structured state (goals, modified files, unresolved bugs, constraints) updated deterministically from events (modified files from tool results, goals from the plan). Done when: tests on sample event streams. Deps: P4-03. SRS: GAP-03.
- [ ] **P4-10 — Compaction.** `harness/context/manager.py`: when context nears the profile limit, drop old history deterministically and reinject the memory artifact; LLM summary stays optional and off by default. Done when: a long scripted session keeps goal and modified files after compaction. Deps: P4-08, P4-09.
- [ ] **P4-11 — Cleanup of unused context stubs.** Remove `scorer.py` and `summarizer.py` and the unused masker unless evals justify them. Done when: nothing imports them. Deps: P4-10.
- [ ] **P4-12 — Tracing export.** Optional Langfuse/OTel export derived from the event log, off by default. Done when: disabled path has no import of optional packages. Deps: P4-03, P0-03. `parallel`
- [ ] **P4-13 — Eval regression check.** Re-run Phase 3 evals with the new context logic on both baseline profiles; record results. Done when: no regression, or a documented reason. Deps: P4-10, P3-06.

---

## Phase 5 — Permissions, Isolation and Escalation

Goal: tiered safety, swappable backends, small-to-SOTA escalation. SRS GAP-06, GAP-07 plus escalation and verification-driven features.

- [ ] **P5-01 — Risk tiers.** `harness/guardrails/tiers.py`: tier 0/1/2 on every `ToolSpec`; command classifier for `run_command` (read-only, local build/test, destructive/network). Done when: classification tests cover common commands and fail closed on unknown ones. Deps: P1-04, P1-12. SRS: GAP-06.
- [ ] **P5-02 — Approval policy.** Policy object (tier to auto/ask/deny) separate from sandbox mode; presets (read-only, workspace-write, full-access). Done when: policy decisions are table-tested. Deps: P5-01.
- [ ] **P5-03 — Approval prompts.** CLI approval flow for tier 2 actions and a non-interactive deny/allow policy for API and eval runs. Done when: ask/approve/deny paths tested with a scripted approver. Deps: P5-02.
- [ ] **P5-04 — Sandbox interface.** Reshape `SandboxBase` so `run_command` always goes through a backend. Done when: the existing local execution is the `LocalRestricted` backend behind the interface. Deps: P1-13.
- [ ] **P5-05 — Docker backend.** Implement `DockerSandbox` (start, stop, exec, workspace mount, resource limits). Done when: integration test marked `docker`, skipped when Docker is absent. Deps: P5-04.
- [ ] **P5-06 — Backend selection.** Profile/config selects a backend; backends are hot-swappable between runs. Done when: the same task runs under two backends in tests. Deps: P5-04, P2-14. SRS: GAP-07.
- [ ] **P5-07 — Diff review.** Reuse `harness/hitl/` for optional edit diff review with accept/reject. Done when: reviewer tested with a scripted responder. Deps: P5-03, P1-10. `parallel`
- [ ] **P5-08 — Escalation router.** `harness/core/router.py`: triggers (loop guard trip, repeated verification failures, repair-count threshold, explicit planning) and per-run cost budget; log escalation events. Done when: trigger tests with fake models. Deps: P2-09, P2-10, P2-07, P4-03.
- [ ] **P5-09 — Planner/executor mode.** SOTA model produces a step plan (ordered steps, files, acceptance check); small model executes one step at a time with fresh context plus the memory artifact. Done when: scripted two-model run completes a multi-step task. Deps: P5-08, P4-10.
- [ ] **P5-10 — `ask_expert` tool.** Budgeted tool sending a compact problem statement to a SOTA model; automatic invocation on configured failure signals. Done when: budget cutoff and trigger tests. Deps: P5-08.
- [ ] **P5-11 — Playbooks.** `harness/core/playbooks.py`: versioned playbook store, selection by task type, loading into the plan. Done when: selection and loading tested; one sample playbook. Deps: P5-09. `parallel` with P5-12.
- [ ] **P5-12 — Best-of-N.** Fork from a checkpoint N times, run deterministic checks, select the winner; cost cap per profile; enabled only when a check exists. Done when: selection logic tested with scripted candidates. Deps: P4-06, P2-10.
- [ ] **P5-13 — Risky-diff review (optional).** Frontier review of the final diff for flagged runs. Done when: flagging rules tested. Deps: P5-08. `parallel`
- [ ] **P5-14 — Eval pass.** Run evals with escalation, planner/executor and best-of-N toggled on and off; report cost per solved task; keep only features that help. Done when: results committed and the doc updated with what stays. Deps: P5-09, P5-10, P5-12, P3-06.

---

## Phase 6 — Lifecycle Hooks and Sub-Agents

Goal: extensibility without touching the core. SRS GAP-04, 05, 10.

- [ ] **P6-01 — Typed hook events.** Define `on_session_start`, `before_model_call`, `before_tool_exec`, `after_tool_exec`, `on_compact`, `on_session_end` with typed payloads. Done when: each event fires at the right point in a scripted run. Deps: P4-03. SRS: GAP-04.
- [ ] **P6-02 — Hook registry.** Replace `harness/hooks/registry.py` with the typed registry; the existing pre/post per-tool hooks become wrappers. Done when: ordering, abort and mutation semantics tested. Deps: P6-01.
- [ ] **P6-03 — Built-in hooks.** Port logging and verification hooks onto the registry. Done when: behaviour matches earlier tests. Deps: P6-02. `parallel`
- [ ] **P6-04 — Extension loader.** Discover and load extensions (tools, sandbox providers, tokenizers) lazily per profile. Done when: an example extension registers a tool without touching core. Deps: P6-02. SRS: GAP-05.
- [ ] **P6-05 — Lazy capability loading.** Unneeded tool schemas never enter the prompt; verify by prompt-size test. Done when: disabled capability adds zero tokens. Deps: P6-04, P2-13.
- [ ] **P6-06 — Sub-agent runner.** `spawn_subagent`: fresh context, isolated budget, returns one synthesized string only. Done when: parent context contains no child reasoning in tests. Deps: P6-02, P1-08. SRS: GAP-10.
- [ ] **P6-07 — Sub-agent limits.** Depth limit, budget inheritance rules, sandbox isolation per sub-agent. Done when: recursion and over-budget cases terminate cleanly. Deps: P6-06.
- [ ] **P6-08 — Docs refresh.** Rewrite README and `reference_docs/architecture.md` to match the new architecture. Done when: no references to the old LangGraph flow remain except as history. Deps: P6-07, P0-04. `docs/runtime.md` replaced by `reference_docs/architecture.md`; approved by vedkcoder, 2026-12-22.

---

## Codegraph (Phase 7+, gated on evals)

Stages from [codegraph-design.md](codegraph-design.md). Stage G0 is P2-11. Each later stage ships only if the eval A/B shows a gain.

### G1 — Definitions and imports

- [ ] **CG-01 — `ast-grep-py` spike.** Parse several real Python files of different sizes, walk all nodes, time it, confirm node kind, range and children APIs. Output: a short written result in `reference_docs/codegraph-design.md` deciding `ast-grep-py` versus `tree-sitter`. Deps: none. `parallel`, can start any time. Output path corrected from `docs/`; approved by vedkcoder, 2026-12-22.
- [ ] **CG-02 — Store and migrations.** `harness/codegraph/store.py`: schema from section 5 (foreign keys, AUTOINCREMENT, indexes, FTS triggers), `PRAGMA foreign_keys=ON` per connection, schema version table. Done when: cascade, set-null and FTS-sync tests pass. Deps: P0-01.
- [ ] **CG-03 — Scanner.** `.gitignore` aware walk, size/binary filters, workspace-confined, symlink rule, `(mtime, size)` then hash comparison. Done when: tests for ignore rules, binary skip, touch-without-change. Deps: P1-03, CG-02.
- [ ] **CG-04 — Python definitions extractor.** Functions, methods, classes, signatures, qualified names, parent links, parse status. Done when: golden-file tests including syntax-broken files. Deps: CG-01.
- [ ] **CG-05 — Python imports extractor and module resolution.** Imports, `src/` layouts and package roots, `__init__.py` re-exports one level. Done when: tests on a fixture package. Deps: CG-04.
- [ ] **CG-06 — Indexer.** Scan, extract and write in per-file transactions; deletions and renames; unchanged-hash skip. Done when: full rebuild equals incremental update in a randomized test. Deps: CG-02, CG-03, CG-05.
- [ ] **CG-07 — Freshness.** Dirty flag set by write and `run_command`, git fast path, session-start full pass. Done when: shell-made edits are visible to the next query. Deps: CG-06, P6-01.
- [ ] **CG-08 — `CodeIndex` protocol and queries.** `lookup`, `outline`, file-level `impact`, `enclosing_symbol` backed by the index; `Page` results. Done when: queries tested on fixture repos. Deps: CG-06.
- [ ] **CG-09 — Tools: `outline`, `symbol`, `impact` (definitions-only).** Register under the `codegraph` capability; disambiguation for more than 3 matches. Done when: tool output is bounded and carries truncation metadata. Deps: CG-08, P6-05.
- [ ] **CG-10 — G1 eval A/B.** Evals with and without the index on the baseline profiles. Done when: results recorded; decision to continue noted. Deps: CG-09, P3-06.

### G2 — References, calls and impact

- [ ] **CG-11 — References and calls extractor.** Populate `refs` with enclosing symbols. Deps: CG-10.
- [ ] **CG-12 — Resolver.** `import_exact`, `scope`, `name_only` with confidence; `self.x` within a class; lazy re-resolution after `SET NULL`. Done when: labelled fixture precision/recall measured per confidence level. Deps: CG-11.
- [ ] **CG-13 — Callers and references queries/tools.** `symbol` shows references and callers with confidence. Deps: CG-12.
- [ ] **CG-14 — Symbol-level `impact` and test mapping.** Dependents plus tests importing the target, with the documented limit. Deps: CG-12.
- [ ] **CG-15 — G2 eval A/B.** Deps: CG-13, CG-14.

### G3 — Repo map

- [ ] **CG-16 — Graph build and personalized PageRank.** In-memory adjacency from `imports` and `refs`. Deps: CG-15.
- [ ] **CG-17 — `repo_map` tool.** Token-budgeted output, focus files from the task, traceback and recent edits; profile toggle for docstring lines. Deps: CG-16, P4-08.
- [ ] **CG-18 — G3 eval A/B.** Deps: CG-17.

### G4 — More languages

- [ ] **CG-19 — TypeScript/JavaScript extractor.** Only when needed by target users. Deps: CG-18.
- [ ] **CG-20 — Go and Rust extractors.** Deps: CG-18. `parallel`
- [ ] **CG-21 — Optional LSP backend (spike).** Deps: CG-18.

---

## Other Extensions (each gated on evals, any order after Phase 5)

- [ ] **EX-01 — Prompt library and modes.** Port `harness/prompts/` and `harness/modes/` onto the new loop; plan mode restricts to tier 0. `PromptRepository.list` already works (bugfix for the `--list-prompts` crash).
- [ ] **EX-02 — Prefix caching.** Re-home `harness/cache/` behind hooks; Anthropic markers, stable prefix ordering for others.
- [ ] **EX-03 — Docs/RAG.** Port `harness/docs/`; loaded lazily; ChromaDB behind an extra.
- [ ] **EX-04 — DAG coordinator.** Port `harness/coordinator/` onto sub-agents with isolated budgets; planner chosen by capability and cost.
- [ ] **EX-05 — MCP and LSP.** Lazy, opt-in.
- [ ] **EX-06 — API layer.** Rebuild `api/` on the event log; SSE streams derive from it.
- [ ] **EX-07 — Deployment.** Dockerfile and compose rebuilt around the optional extras.
- [ ] **EX-08 — Trajectory export.** Export test-verified successful runs from run records for fine-tuning and playbook mining.
- [ ] **EX-09 — Distillation experiment.** Fine-tune a small model on exported trajectories; re-run evals. Deps: EX-08, P3-06.

---

## Suggested first sprint

Tasks with no unmet dependencies that unblock the most work, in a sensible merge order:

1. P0-01, P0-02, P0-03, P0-04
2. P1-01, then P1-02, P1-03, P1-04 (parallel)
3. P1-06, P1-07, P1-05
4. P1-08, then P1-09, P1-10, P1-11, P1-12 (parallel)
5. P1-13, P1-14, P1-15
6. CG-01 (the spike) at any point alongside the above
