"""Discovery of Rust and Python test files from positional inputs."""

import glob
import os
from pathlib import Path

from . import parsing

PRUNED_DIRS = {".git", "target"}
TEST_SUFFIXES = tuple(
    ext for parser in parsing.PARSERS for ext in parser.EXTENSIONS
)


def _is_test_file(name):
    return name.endswith(TEST_SUFFIXES)


def _is_pruned(path):
    return any(part in PRUNED_DIRS for part in Path(path).parts)


def discover(inputs):
    """Expand directories/globs to sorted, deduped test-file paths (absolute)."""
    found = set()
    for raw in inputs:
        if os.path.isdir(raw):
            for root, dirs, files in os.walk(raw):
                dirs[:] = sorted(d for d in dirs if d not in PRUNED_DIRS)
                for name in sorted(files):
                    if _is_test_file(name):
                        found.add(os.path.abspath(os.path.join(root, name)))
        elif os.path.isfile(raw):
            if _is_test_file(raw) and not _is_pruned(raw):
                found.add(os.path.abspath(raw))
        else:
            for match in glob.glob(raw, recursive=True):
                if os.path.isfile(match) and _is_test_file(match) and not _is_pruned(match):
                    found.add(os.path.abspath(match))
    return sorted(found)


def relative_posix(path, cwd=None):
    """POSIX path of *path* relative to *cwd* (default: current directory)."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(cwd or os.getcwd()))
    return Path(rel).as_posix()
