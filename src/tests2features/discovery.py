"""Discovery of Rust test files from positional inputs."""

import glob
import os
from pathlib import Path

PRUNED_DIRS = {".git", "target"}


def _is_pruned(path):
    return any(part in PRUNED_DIRS for part in Path(path).parts)


def discover(inputs):
    """Expand directories/globs to sorted, deduped ``*.rs`` paths (absolute)."""
    found = set()
    for raw in inputs:
        if os.path.isdir(raw):
            for root, dirs, files in os.walk(raw):
                dirs[:] = sorted(d for d in dirs if d not in PRUNED_DIRS)
                for name in sorted(files):
                    if name.endswith(".rs"):
                        found.add(os.path.abspath(os.path.join(root, name)))
        elif os.path.isfile(raw):
            if raw.endswith(".rs") and not _is_pruned(raw):
                found.add(os.path.abspath(raw))
        else:
            for match in glob.glob(raw, recursive=True):
                if os.path.isfile(match) and match.endswith(".rs") and not _is_pruned(match):
                    found.add(os.path.abspath(match))
    return sorted(found)


def relative_posix(path, cwd=None):
    """POSIX path of *path* relative to *cwd* (default: current directory)."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(cwd or os.getcwd()))
    return Path(rel).as_posix()
