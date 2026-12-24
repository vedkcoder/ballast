"""
Ballast CLI

Usage:
    python main.py "Create hello.py that prints Hello World"
    python main.py --provider openai --model gpt-4o "Add type hints"
    python main.py --mode plan "How should we refactor auth?"
    python main.py --prompt code_reviewer "Review src/parser.py"
    python main.py --tools filesystem,git "Fix the failing test"
    python main.py --sandbox "Run the test suite"
    python main.py --hitl "Refactor parser.py"
    python main.py --session sessions/prior.jsonl "Continue"
    python main.py --dag "Build a CRUD API with tests and docs"
    python main.py --list-prompts
"""

import argparse
import os
import sys


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="ballast", description="Self-hosted coding agent harness"
    )
    p.add_argument("task", nargs="?", help="Task description (reads stdin if omitted)")
    p.add_argument(
        "--provider", "-p", default=None, help="Model provider: anthropic|openai|ollama"
    )
    p.add_argument("--model", "-m", default=None, help="Model name")
    p.add_argument(
        "--mode", "-M", default="code", choices=["code", "plan"], help="Agent mode"
    )
    p.add_argument("--prompt", "-P", default=None, help="Prompt template name")
    p.add_argument(
        "--tools", "-t", default=None, help="Comma-separated tool categories"
    )
    p.add_argument(
        "--session", "-s", default=None, help="Resume from .jsonl session file"
    )
    p.add_argument("--sandbox", action="store_true", help="Enable Docker sandbox")
    p.add_argument("--sandbox-image", default=None, help="Docker image for sandbox")
    p.add_argument(
        "--hitl", action="store_true", help="Enable HITL review for file writes"
    )
    p.add_argument(
        "--allow-path",
        action="append",
        dest="allow_paths",
        metavar="PATH",
        help="Allowlist path for file tools (repeatable)",
    )
    p.add_argument(
        "--block-cmd",
        action="append",
        dest="block_cmds",
        metavar="PATTERN",
        help="Block bash commands matching pattern (repeatable)",
    )
    p.add_argument(
        "--no-guardrails", action="store_true", help="Disable all guardrails"
    )
    p.add_argument(
        "--doc",
        "-d",
        action="append",
        dest="docs",
        metavar="PATH",
        help="Ingest document into context (repeatable)",
    )
    p.add_argument(
        "--dag", action="store_true", help="Decompose task into parallel DAG of agents"
    )
    p.add_argument(
        "--dag-file",
        default=None,
        help="Load DAG from YAML file (skips LLM decomposition)",
    )
    p.add_argument(
        "--max-workers", type=int, default=None, help="Max parallel DAG worker agents"
    )
    p.add_argument(
        "--list-prompts",
        action="store_true",
        help="List available prompt templates and exit",
    )
    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.list_prompts:
        from harness.prompts import repository

        print("\n".join(repository.list()))
        return

    if args.sandbox:
        os.environ["HARNESS_SANDBOX"] = "1"
    if args.sandbox_image:
        os.environ["HARNESS_SANDBOX_IMAGE"] = args.sandbox_image
    if args.hitl:
        os.environ["HARNESS_HITL"] = "1"

    if not args.no_guardrails:
        from harness.guardrails.engine import guardrails
        from harness.guardrails.builtin import PathAllowlist, CommandBlocklist

        if args.allow_paths:
            guardrails.register(PathAllowlist(args.allow_paths))
        if args.block_cmds:
            guardrails.register(CommandBlocklist(args.block_cmds))

    task = args.task
    if not task:
        if sys.stdin.isatty():
            print("Enter task (Ctrl-D to submit):", file=sys.stderr)
        task = sys.stdin.read().strip()
    if not task:
        print("[error] No task provided.", file=sys.stderr)
        sys.exit(1)

    tool_categories = [c.strip() for c in args.tools.split(",")] if args.tools else None

    if args.dag:
        from harness.coordinator import run_dag

        results = run_dag(
            task, dag_path=args.dag_file, max_parallel_workers=args.max_workers
        )
        for nid, result in results.items():
            print(f"\n--- [{nid}] ---\n{result}")
        return

    from harness.runtime import run

    run(
        task=task,
        provider=args.provider,
        model=args.model,
        mode_name=args.mode,
        prompt_name=args.prompt,
        tool_categories=tool_categories,
        session_file=args.session,
        doc_paths=args.docs,
    )


if __name__ == "__main__":
    main()
