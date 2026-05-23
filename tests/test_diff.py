"""Tests for diff parsing."""
from __future__ import annotations

from diffsense.diff import filter_reviewable, parse_diff

SAMPLE_DIFF = """\
diff --git a/src/auth.py b/src/auth.py
index 1234567..abcdefg 100644
--- a/src/auth.py
+++ b/src/auth.py
@@ -10,7 +10,10 @@ def login(user, password):
     if not user:
         raise ValueError
-    return check(user, password)
+    token = check(user, password)
+    if not token:
+        raise ValueError("bad credentials")
+    return token

diff --git a/package-lock.json b/package-lock.json
index aaa..bbb 100644
--- a/package-lock.json
+++ b/package-lock.json
@@ -1,3 +1,3 @@
-old line
+new line
"""

NEW_FILE_DIFF = """\
diff --git a/scripts/new_tool.py b/scripts/new_tool.py
new file mode 100644
index 0000000..1111111
--- /dev/null
+++ b/scripts/new_tool.py
@@ -0,0 +1,3 @@
+def main():
+    print('hi')
+
"""

DELETED_FILE_DIFF = """\
diff --git a/old.py b/old.py
deleted file mode 100644
index 1234567..0000000
--- a/old.py
+++ /dev/null
@@ -1,2 +0,0 @@
-print('bye')
-
"""

RENAMED_FILE_DIFF = """\
diff --git a/a.py b/b.py
similarity index 90%
rename from a.py
rename to b.py
"""


def test_parse_single_file_with_one_hunk():
    files = parse_diff(SAMPLE_DIFF)
    assert len(files) == 2
    auth = files[0]
    assert auth.path == "src/auth.py"
    assert len(auth.hunks) == 1
    h = auth.hunks[0]
    assert h.new_start == 10
    assert "token = check" in "\n".join(h.added_lines)


def test_parse_new_file():
    files = parse_diff(NEW_FILE_DIFF)
    assert files[0].is_new is True
    assert files[0].path == "scripts/new_tool.py"


def test_parse_deleted_file():
    files = parse_diff(DELETED_FILE_DIFF)
    assert files[0].is_deleted is True


def test_parse_renamed_file():
    files = parse_diff(RENAMED_FILE_DIFF)
    assert files[0].is_renamed is True
    assert files[0].old_path == "a.py"
    assert files[0].path == "b.py"


def test_filter_drops_lockfiles():
    files = parse_diff(SAMPLE_DIFF)
    kept = filter_reviewable(files, {".py"}, {"package-lock.json"})
    assert [f.path for f in kept] == ["src/auth.py"]


def test_filter_drops_deleted():
    files = parse_diff(DELETED_FILE_DIFF)
    kept = filter_reviewable(files, {".py"}, set())
    assert kept == []


def test_empty_diff_returns_empty_list():
    assert parse_diff("") == []
    assert parse_diff("   \n") == []
