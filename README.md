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
