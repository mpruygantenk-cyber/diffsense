"""Command-line interface.

Commands:
    diffsense review <base> [head]   — review a diff between two refs
    diffsense staged                 — review staged changes
    diffsense info                   — print loaded config
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List

from rich.console import Console

from .config import Config
from .diff import filter_reviewable, get_diff, get_staged_diff, parse_diff
from .llm import build_llm
from .report import render_json, render_markdown, render_terminal
from .reviewer import review_files
from .rules import run_heuristics

console = Console()


def _load_cfg(args: argparse.Namespace) -> Config:
    overrides = {}
    if args.llm_provider:
        overrides["llm_provider"] = args.llm_provider
    if args.llm_model:
        overrides["llm_model"] = args.llm_model
    if args.max_files is not None:
        overrides["max_files_per_review"] = args.max_files
    return Config(**overrides)


def _do_review(diff_text: str, args: argparse.Namespace, label: str) -> int:
    cfg = _load_cfg(args)
    files = parse_diff(diff_text)
    if not files:
        console.print(f"[yellow]Empty diff: {label}[/yellow]")
        return 0
    reviewable = filter_reviewable(files, cfg.review_extensions, cfg.ignore_paths)
    console.print(f"[cyan]Reviewing {len(reviewable)} file(s) ({len(files)} in diff)[/cyan]")

    heuristic_findings = run_heuristics(reviewable, cfg.max_hunks_per_file)
    console.print(f"  heuristics:  {len(heuristic_findings)} finding(s)")

    llm_findings = []
    if not args.heuristics_only:
        try:
            llm = build_llm(cfg)
        except RuntimeError as e:
            console.print(f"[red]LLM unavailable:[/red] {e}")
            console.print("[yellow]Falling back to heuristics only.[/yellow]")
        else:
            def progress(i, n, path):
                console.print(f"  [{i}/{n}] reviewing {path}…", end="\r")

            llm_findings = review_files(reviewable, cfg, llm, on_progress=progress)
            console.print(" " * 80, end="\r")
            console.print(f"  llm review:  {len(llm_findings)} finding(s)")

    findings = heuristic_findings + llm_findings
    severity_rank = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (f.file, f.line, severity_rank.get(f.severity, 3)))

    console.print()
    if args.format == "json":
        print(render_json(findings))
    elif args.format == "markdown":
        print(render_markdown(findings))
    else:
        render_terminal(console, findings)

    has_errors = any(f.severity == "error" for f in findings)
    return 1 if (has_errors and args.fail_on_error) else 0


def cmd_review(args: argparse.Namespace) -> int:
    diff_text = get_diff(args.base, args.head, cwd=Path.cwd())
    return _do_review(diff_text, args, label=f"{args.base}…{args.head}")


def cmd_staged(args: argparse.Namespace) -> int:
    diff_text = get_staged_diff(cwd=Path.cwd())
    return _do_review(diff_text, args, label="staged")


def cmd_info(args: argparse.Namespace) -> int:
    cfg = _load_cfg(args)
    console.print(f"data_dir        : {cfg.data_dir}")
    console.print(f"llm_provider    : {cfg.llm_provider}")
    console.print(f"llm_model       : {cfg.llm_model}")
    console.print(f"max_files       : {cfg.max_files_per_review}")
    console.print(f"max_hunks/file  : {cfg.max_hunks_per_file}")
    console.print(f"extensions      : {', '.join(sorted(cfg.review_extensions))}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="diffsense", description="AI-assisted code review for git diffs.")

    p.add_argument("--llm-provider", choices=["anthropic", "openai", "mimo"])
    p.add_argument("--llm-model")
    p.add_argument("--max-files", type=int, default=None)
    p.add_argument("--format", choices=["terminal", "markdown", "json"], default="terminal")
    p.add_argument("--heuristics-only", action="store_true", help="Skip LLM pass")
    p.add_argument("--fail-on-error", action="store_true", help="Exit 1 if any error-severity finding")

    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("review", help="Review diff between two refs")
    s.add_argument("base", help="Base ref (e.g. origin/main)")
    s.add_argument("head", nargs="?", default="HEAD", help="Head ref (default HEAD)")
    s.set_defaults(func=cmd_review)

    s = sub.add_parser("staged", help="Review currently staged changes")
    s.set_defaults(func=cmd_staged)

    s = sub.add_parser("info", help="Print loaded config")
    s.set_defaults(func=cmd_info)

    return p


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except RuntimeError as e:
        console.print(f"[red]error:[/red] {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
