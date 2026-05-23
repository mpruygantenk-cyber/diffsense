"""Cheap heuristic checks that run BEFORE the LLM.

Two reasons to have these:
  1. Some patterns (committed secrets, oversized hunks) are caught more
     reliably by regex than by a model that might wave them through.
  2. Each rule hit is a free signal in the final report — no token cost.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List

from .diff import FileDiff


@dataclass
class Finding:
    severity: str  # "info" | "warn" | "error"
    rule: str
    file: str
    line: int  # 1-based line in NEW file; 0 if not line-specific
    message: str


# ─── secret patterns ────────────────────────────────────────────────────

# Each rule is (regex, description). Anchored to be specific; we accept some
# false negatives over false-positive spam.
SECRET_PATTERNS = [
    (re.compile(r"AKIA[0-9A-Z]{16}"),                    "AWS access key id"),
    (re.compile(r"(?i)aws_secret_access_key\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{40}['\"]?"),
                                                          "AWS secret access key"),
    (re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),           "Anthropic API key"),
    (re.compile(r"sk-[A-Za-z0-9]{32,}"),                 "OpenAI-style API key"),
    (re.compile(r"ghp_[A-Za-z0-9]{30,}"),                "GitHub personal access token"),
    (re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),        "Slack token"),
    (re.compile(r"-----BEGIN (RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
                                                          "Private key block"),
]


def _scan_secrets(file: FileDiff) -> List[Finding]:
    out: List[Finding] = []
    for hunk in file.hunks:
        new_line = hunk.new_start - 1
        for raw in hunk.body.splitlines():
            if raw.startswith("+++"):
                continue
            if raw.startswith("+"):
                new_line += 1
                content = raw[1:]
                for pattern, desc in SECRET_PATTERNS:
                    if pattern.search(content):
                        out.append(
                            Finding(
                                severity="error",
                                rule="secret",
                                file=file.path,
                                line=new_line,
                                message=f"Possible secret committed: {desc}",
                            )
                        )
            elif raw.startswith("-"):
                pass  # removed lines don't advance new_line
            else:
                new_line += 1
    return out


# ─── size & churn rules ────────────────────────────────────────────────

def _scan_size(file: FileDiff, max_hunks: int) -> List[Finding]:
    out: List[Finding] = []
    if len(file.hunks) > max_hunks:
        out.append(
            Finding(
                severity="warn",
                rule="hunk_count",
                file=file.path,
                line=0,
                message=f"{len(file.hunks)} hunks in one file — consider splitting the change",
            )
        )
    added = sum(len(h.added_lines) for h in file.hunks)
    if added > 400:
        out.append(
            Finding(
                severity="info",
                rule="large_addition",
                file=file.path,
                line=0,
                message=f"+{added} lines added — large enough that human review will skim",
            )
        )
    return out


# ─── debug & TODO rules ─────────────────────────────────────────────────

_DEBUG_PATTERNS = [
    (re.compile(r"\bconsole\.log\b"),       "console.log left in code"),
    (re.compile(r"\bprint\("),              "stray print() — likely debug"),
    (re.compile(r"\bdebugger;"),            "debugger; statement"),
    (re.compile(r"\bbinding\.pry\b"),       "binding.pry breakpoint"),
    (re.compile(r"\b(TODO|FIXME|XXX|HACK)\b"), "TODO/FIXME comment introduced"),
]


def _scan_debug(file: FileDiff) -> List[Finding]:
    out: List[Finding] = []
    for hunk in file.hunks:
        new_line = hunk.new_start - 1
        for raw in hunk.body.splitlines():
            if raw.startswith("+++"):
                continue
            if raw.startswith("+"):
                new_line += 1
                content = raw[1:]
                for pattern, desc in _DEBUG_PATTERNS:
                    if pattern.search(content):
                        out.append(
                            Finding(
                                severity="warn" if "TODO" not in desc else "info",
                                rule="debug_artifact",
                                file=file.path,
                                line=new_line,
                                message=desc,
                            )
                        )
            elif not raw.startswith("-"):
                new_line += 1
    return out


def run_heuristics(files: List[FileDiff], max_hunks_per_file: int) -> List[Finding]:
    out: List[Finding] = []
    for f in files:
        out.extend(_scan_secrets(f))
        out.extend(_scan_size(f, max_hunks_per_file))
        out.extend(_scan_debug(f))
    # stable ordering: file → line → severity
    severity_rank = {"error": 0, "warn": 1, "info": 2}
    out.sort(key=lambda f: (f.file, f.line, severity_rank.get(f.severity, 3)))
    return out
