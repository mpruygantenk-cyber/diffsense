"""Tests for the heuristic rule layer."""
from __future__ import annotations

from diffsense.diff import parse_diff
from diffsense.rules import run_heuristics


def _make_diff(added_lines):
    body = "@@ -1,1 +1,{n} @@\n".format(n=len(added_lines)) + "\n".join(
        "+" + line for line in added_lines
    )
    return f"""\
diff --git a/x.py b/x.py
index 111..222 100644
--- a/x.py
+++ b/x.py
{body}
"""


def test_detects_openai_key():
    diff = _make_diff(['key = "sk-abcd1234efgh5678ijkl9012mnop3456qr"'])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    assert any(f.rule == "secret" and f.severity == "error" for f in findings)


def test_detects_aws_access_key_id():
    diff = _make_diff(['AWS_ID = "AKIAIOSFODNN7EXAMPLE"'])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    assert any("AWS" in f.message for f in findings)


def test_detects_github_token():
    diff = _make_diff(['token = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"'])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    assert any("GitHub" in f.message for f in findings)


def test_detects_print_debug():
    diff = _make_diff(['print("debug here")'])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    assert any(f.rule == "debug_artifact" for f in findings)


def test_detects_todo_comment():
    diff = _make_diff(['# TODO: handle this edge case'])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    assert any("TODO" in f.message for f in findings)


def test_no_findings_on_clean_diff():
    diff = _make_diff([
        'def add(a, b):',
        '    return a + b',
    ])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    assert findings == []


def test_findings_sorted_by_file_line_severity():
    diff = _make_diff([
        'token = "ghp_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"',  # line 1 error
        'print("hi")',                                          # line 2 warn
    ])
    files = parse_diff(diff)
    findings = run_heuristics(files, max_hunks_per_file=20)
    # error before warn at same/lower line
    assert findings[0].severity == "error"
