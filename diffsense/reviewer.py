"""LLM-driven review pass over the filtered diff.

The model is asked to emit a JSON array of comments with strict schema, so
they slot directly into the same Finding type used by the heuristic layer.
That means the final report is uniform regardless of source.
"""
from __future__ import annotations

import json
import re
from typing import Iterable, List

from .config import Config
from .diff import FileDiff
from .llm import LLM, Message
from .rules import Finding

SYSTEM_PROMPT = """\
You are an experienced staff engineer reviewing a code change. You receive a
single file's diff at a time. Comment ONLY on real issues introduced or
exposed by this diff. Skip stylistic nitpicks and praise.

Focus on:
  1. Correctness bugs (wrong logic, off-by-one, null handling, race conditions)
  2. Security issues (injection, auth bypass, secrets in code, unsafe deserialization)
  3. Resource leaks (unclosed files/connections, unbounded growth)
  4. API contract changes that will break callers
  5. Tests missing for non-trivial new logic

Reply with a JSON array (no markdown fences, no prose). Each item is:

    {"severity": "error" | "warn" | "info",
     "line": <int, 1-based in NEW file, 0 if file-level>,
     "rule": "<short snake_case label>",
     "message": "<one-sentence finding, no prose preamble>"}

If the diff has no real issues, return [].
Keep messages under 200 chars. Prefer concrete fixes over vague warnings.
"""

_JSON_ARRAY_RE = re.compile(r"\[[\s\S]*\]")


def _render_file_diff(file: FileDiff, max_chars: int) -> str:
    """Render one FileDiff back into a clean unified diff for the LLM."""
    header = f"=== FILE: {file.path}"
    if file.is_new:
        header += "  (new file)"
    if file.is_renamed and file.old_path:
        header += f"  (renamed from {file.old_path})"
    parts = [header, ""]
    used = len(header)
    for hunk in file.hunks:
        block = f"{hunk.header}\n{hunk.body}"
        if used + len(block) > max_chars:
            parts.append(f"... [{len(file.hunks) - file.hunks.index(hunk)} hunks omitted]")
            break
        parts.append(block)
        used += len(block)
    return "\n".join(parts)


def _parse_findings(file_path: str, raw: str) -> List[Finding]:
    blob = raw.strip()
    if not blob:
        return []
    if not blob.startswith("["):
        m = _JSON_ARRAY_RE.search(blob)
        if not m:
            return []
        blob = m.group(0)
    try:
        items = json.loads(blob)
    except json.JSONDecodeError:
        return []
    if not isinstance(items, list):
        return []

    out: List[Finding] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        sev = str(item.get("severity", "info")).lower()
        if sev not in {"error", "warn", "info"}:
            sev = "info"
        try:
            line = int(item.get("line", 0))
        except (TypeError, ValueError):
            line = 0
        rule = str(item.get("rule", "review")).strip() or "review"
        message = str(item.get("message", "")).strip()
        if not message:
            continue
        out.append(Finding(severity=sev, rule=rule, file=file_path, line=line, message=message))
    return out


def review_files(
    files: Iterable[FileDiff],
    cfg: Config,
    llm: LLM,
    on_progress=None,
) -> List[Finding]:
    findings: List[Finding] = []
    files = list(files)[: cfg.max_files_per_review]
    for i, file in enumerate(files, start=1):
        if on_progress:
            on_progress(i, len(files), file.path)
        rendered = _render_file_diff(file, cfg.max_chars_per_hunk * cfg.max_hunks_per_file)
        messages: List[Message] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": rendered},
        ]
        raw = llm.chat(messages)
        findings.extend(_parse_findings(file.path, raw))
    severity_rank = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (f.file, f.line, severity_rank.get(f.severity, 3)))
    return findings
