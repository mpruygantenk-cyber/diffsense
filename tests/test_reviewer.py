"""Tests for the LLM-driven reviewer (with a stub LLM)."""
from __future__ import annotations

from typing import List

from diffsense.config import Config
from diffsense.diff import parse_diff
from diffsense.llm import LLM, Message
from diffsense.reviewer import _parse_findings, review_files


class StubLLM(LLM):
    def __init__(self, reply: str) -> None:
        self._reply = reply
        self.calls = 0

    def chat(self, messages: List[Message]) -> str:
        self.calls += 1
        return self._reply


SMALL_DIFF = """\
diff --git a/m.py b/m.py
index 111..222 100644
--- a/m.py
+++ b/m.py
@@ -1,2 +1,2 @@
-print("a")
+print("b")
"""


def test_parse_findings_handles_pure_json():
    out = _parse_findings("x.py", '[{"severity":"warn","line":3,"rule":"r","message":"m"}]')
    assert len(out) == 1
    assert out[0].rule == "r"
    assert out[0].file == "x.py"


def test_parse_findings_handles_empty_array():
    assert _parse_findings("x.py", "[]") == []


def test_parse_findings_handles_prose_wrapped():
    raw = 'Here you go:\n[{"severity":"info","line":1,"rule":"r","message":"hi"}]\n\nDone.'
    out = _parse_findings("x.py", raw)
    assert len(out) == 1
    assert out[0].message == "hi"


def test_parse_findings_drops_invalid_entries():
    raw = '[{"severity":"error","message":"ok","line":1,"rule":"r"}, {"bogus":true}, {"message":""}]'
    out = _parse_findings("x.py", raw)
    assert len(out) == 1


def test_parse_findings_normalizes_bad_severity():
    out = _parse_findings("x.py", '[{"severity":"spicy","line":0,"rule":"r","message":"m"}]')
    assert out[0].severity == "info"


def test_parse_findings_returns_empty_on_garbage():
    assert _parse_findings("x.py", "totally not json") == []
    assert _parse_findings("x.py", "") == []


def test_review_files_calls_llm_per_file():
    cfg = Config()
    files = parse_diff(SMALL_DIFF + SMALL_DIFF.replace("m.py", "n.py"))
    llm = StubLLM("[]")
    review_files(files, cfg, llm)
    assert llm.calls == 2


def test_review_files_respects_max_files():
    cfg = Config(max_files_per_review=1)
    files = parse_diff(SMALL_DIFF + SMALL_DIFF.replace("m.py", "n.py"))
    llm = StubLLM("[]")
    review_files(files, cfg, llm)
    assert llm.calls == 1
