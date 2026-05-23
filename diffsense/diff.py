"""Parse unified git diff output into structured FileDiff / Hunk objects.

We don't reinvent the wheel here — git is asked for its own unified diff and
we parse the well-defined ``diff --git`` blocks. The output keeps enough
context (line numbers, raw hunk header) that the LLM can comment with the
correct line numbers in the new file.
"""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class Hunk:
    header: str
    new_start: int
    new_lines: int
    old_start: int
    old_lines: int
    body: str  # raw hunk body, including ' ', '+' and '-' prefixed lines

    @property
    def added_lines(self) -> List[str]:
        return [ln[1:] for ln in self.body.splitlines() if ln.startswith("+") and not ln.startswith("+++")]

    @property
    def removed_lines(self) -> List[str]:
        return [ln[1:] for ln in self.body.splitlines() if ln.startswith("-") and not ln.startswith("---")]


@dataclass
class FileDiff:
    path: str
    old_path: Optional[str]
    is_new: bool
    is_deleted: bool
    is_renamed: bool
    hunks: List[Hunk] = field(default_factory=list)

    @property
    def extension(self) -> str:
        return Path(self.path).suffix.lower()


def get_diff(base_ref: str, head_ref: str = "HEAD", cwd: Optional[Path] = None) -> str:
    """Shell out to git for a unified diff between two refs."""
    cmd = ["git", "diff", "--unified=3", "--no-color", f"{base_ref}...{head_ref}"]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git diff failed: {result.stderr.strip()}")
    return result.stdout


def get_staged_diff(cwd: Optional[Path] = None) -> str:
    """Diff of staged changes (what `git commit` would record)."""
    cmd = ["git", "diff", "--cached", "--unified=3", "--no-color"]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git diff --cached failed: {result.stderr.strip()}")
    return result.stdout


def parse_diff(text: str) -> List[FileDiff]:
    """Parse unified diff text into FileDiff blocks."""
    if not text.strip():
        return []

    files: List[FileDiff] = []
    current: Optional[FileDiff] = None
    current_hunk_lines: List[str] = []
    current_hunk_header: Optional[str] = None
    current_meta: Optional[tuple] = None

    def flush_hunk() -> None:
        nonlocal current_hunk_lines, current_hunk_header, current_meta
        if current is not None and current_hunk_header is not None:
            old_start, old_lines, new_start, new_lines = current_meta or (0, 0, 0, 0)
            current.hunks.append(
                Hunk(
                    header=current_hunk_header,
                    old_start=old_start,
                    old_lines=old_lines,
                    new_start=new_start,
                    new_lines=new_lines,
                    body="\n".join(current_hunk_lines),
                )
            )
        current_hunk_lines = []
        current_hunk_header = None
        current_meta = None

    for line in text.splitlines():
        if line.startswith("diff --git "):
            flush_hunk()
            # diff --git a/path b/path
            parts = line.split()
            a_path = parts[2][2:] if len(parts) >= 4 else ""
            b_path = parts[3][2:] if len(parts) >= 4 else ""
            current = FileDiff(
                path=b_path or a_path,
                old_path=a_path if a_path != b_path else None,
                is_new=False,
                is_deleted=False,
                is_renamed=a_path != b_path and bool(a_path) and bool(b_path),
            )
            files.append(current)
            continue

        if current is None:
            continue

        if line.startswith("new file mode"):
            current.is_new = True
            continue
        if line.startswith("deleted file mode"):
            current.is_deleted = True
            continue
        if line.startswith("rename from") or line.startswith("rename to"):
            current.is_renamed = True
            continue
        if line.startswith("index ") or line.startswith("--- ") or line.startswith("+++ "):
            continue

        m = HUNK_HEADER_RE.match(line)
        if m:
            flush_hunk()
            old_start = int(m.group(1))
            old_lines = int(m.group(2) or 1)
            new_start = int(m.group(3))
            new_lines = int(m.group(4) or 1)
            current_meta = (old_start, old_lines, new_start, new_lines)
            current_hunk_header = line
            continue

        if current_hunk_header is not None:
            current_hunk_lines.append(line)

    flush_hunk()
    return files


def filter_reviewable(
    files: List[FileDiff],
    review_extensions: set,
    ignore_paths: set,
) -> List[FileDiff]:
    """Drop deleted files, binary-ish files, vendored lockfiles."""
    out: List[FileDiff] = []
    for f in files:
        if f.is_deleted:
            continue
        if Path(f.path).name in ignore_paths:
            continue
        if f.extension and f.extension not in review_extensions:
            continue
        if not f.hunks:
            continue
        out.append(f)
    return out
