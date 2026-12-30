#!/usr/bin/env python3
"""Check that every running test carries a @case annotation.

Joins annotated test defs against discovered tests on (file, def-line).
Exits 1 if either side is non-empty.
"""

import re
import sys
import unittest
from pathlib import Path

CASE_RE = re.compile(r"^\s*#\s*@case\b")
DEF_RE = re.compile(r"^\s*def\s+test_\w+")


def annotated_tests(root):
    """Return {(rel_posix_path, def_line + 1)} for @case-annotated test defs."""
    root = Path(root)
    found = set()
    for path in sorted(root.rglob("*.py")):
        lines = path.read_text().splitlines()
        i = 0
        while i < len(lines):
            if not lines[i].lstrip().startswith("#"):
                i += 1
                continue
            start = i
            while i < len(lines) and lines[i].lstrip().startswith("#"):
                i += 1
            if not any(CASE_RE.match(ln) for ln in lines[start:i]):
                continue
            # Skip blank lines and decorators to the def.
            while i < len(lines) and (
                not lines[i].strip() or lines[i].lstrip().startswith("@")
            ):
                i += 1
            if i < len(lines) and DEF_RE.match(lines[i]):
                rel = path.relative_to(root).as_posix()
                found.add((rel, i + 1))
    return found


def run_tests():
    """Return {(rel_posix_path, first_line)} for every discovered test."""
    suite = unittest.defaultTestLoader.discover("tests")
    found = set()

    def walk(s):
        for t in s:
            if isinstance(t, unittest.TestSuite):
                walk(t)
            else:
                code = getattr(t, t._testMethodName).__code__
                rel = Path(code.co_filename).relative_to(Path.cwd()).as_posix()
                found.add((rel, code.co_firstlineno))

    walk(suite)
    return found


def main():
    annotated = annotated_tests(".")
    running = run_tests()

    print(f"detected {len(running)} tests")

    missing = sorted(running - annotated)
    stale = sorted(annotated - running)

    for file, line in missing:
        print(f"{file}:{line}: test runs without a @case annotation")
    for file, line in stale:
        print(f"{file}:{line}: @case block has no running test")

    return 1 if missing or stale else 0


if __name__ == "__main__":
    sys.exit(main())