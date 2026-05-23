"""Render findings as terminal, markdown, or JSON output."""
from __future__ import annotations

import json
from collections import defaultdict
from typing import List

from rich.console import Console
from rich.table import Table

from .rules import Finding

SEVERITY_COLORS = {"error": "red", "warn": "yellow", "info": "cyan"}
SEVERITY_GLYPHS = {"error": "✖", "warn": "⚠", "info": "·"}


def render_terminal(console: Console, findings: List[Finding], source_labels: dict | None = None) -> None:
    if not findings:
        console.print("[green]No findings.[/green]")
        return

    by_file: dict[str, List[Finding]] = defaultdict(list)
    for f in findings:
        by_file[f.file].append(f)

    counts = {"error": 0, "warn": 0, "info": 0}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1

    summary_bits = []
    for sev in ("error", "warn", "info"):
        if counts.get(sev):
            color = SEVERITY_COLORS[sev]
            summary_bits.append(f"[{color}]{counts[sev]} {sev}[/{color}]")
    console.print("  ".join(summary_bits))
    console.print()

    for path, items in by_file.items():
        console.print(f"[bold]{path}[/bold]")
        for f in items:
            color = SEVERITY_COLORS.get(f.severity, "white")
            glyph = SEVERITY_GLYPHS.get(f.severity, "?")
            line_str = f"L{f.line}" if f.line else "—"
            label = f.rule
            if source_labels and f.rule in source_labels:
                label = source_labels[f.rule]
            console.print(f"  [{color}]{glyph}[/{color}] [{color}]{line_str:>5}[/{color}]  [{color}]{label}[/{color}]  {f.message}")
        console.print()


def render_markdown(findings: List[Finding]) -> str:
    if not findings:
        return "## Code review\n\nNo findings.\n"

    lines = ["## Code review", ""]
    by_file: dict[str, List[Finding]] = defaultdict(list)
    for f in findings:
        by_file[f.file].append(f)

    for path, items in by_file.items():
        lines.append(f"### `{path}`")
        lines.append("")
        lines.append("| severity | line | rule | finding |")
        lines.append("|---|---|---|---|")
        for f in items:
            line_str = str(f.line) if f.line else "—"
            msg = f.message.replace("|", "\\|")
            lines.append(f"| **{f.severity}** | {line_str} | `{f.rule}` | {msg} |")
        lines.append("")
    return "\n".join(lines)


def render_json(findings: List[Finding]) -> str:
    return json.dumps(
        [
            {
                "severity": f.severity,
                "rule": f.rule,
                "file": f.file,
                "line": f.line,
                "message": f.message,
            }
            for f in findings
        ],
        indent=2,
    )
