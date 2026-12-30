"""Parsing of annotation blocks: ``//!``/``///`` for Rust, ``#`` for Python."""

import re
from dataclasses import dataclass, field

_TAG_RE = re.compile(r"^@([A-Za-z_][A-Za-z0-9_]*)\b\s*(.*)$")


def normalize(text):
    return re.sub(r"\s+", " ", text).strip()


def _strip_comment(line, prefix):
    stripped = line.lstrip()
    if not stripped.startswith(prefix):
        return None
    return stripped[len(prefix):]


def parse_block(lines, prefix):
    """Parse one maximal run of *prefix* comment lines.

    A line with no ``@tag`` continues the previous tag (joined with a
    single space); prose with no preceding tag is ignored. A repeated
    tag replaces the earlier value (last tag wins).
    """
    result = {}
    current = None
    for line in lines:
        rest = _strip_comment(line, prefix)
        if rest is None:
            continue
        rest = rest.strip()
        if not rest:
            continue
        match = _TAG_RE.match(rest)
        if match:
            current = match.group(1)
            result[current] = normalize(match.group(2))
        elif current is not None:
            if result[current]:
                result[current] = normalize(result[current] + " " + rest)
            else:
                result[current] = normalize(rest)
    return result


@dataclass
class AnnotationBlock:
    """One maximal run of comment lines, with its 1-based start line."""

    annotations: dict = field(default_factory=dict)
    line: int = 0

    def __getitem__(self, key):
        return self.annotations[key]


@dataclass
class ParsedTest:
    annotations: dict = field(default_factory=dict)
    block_line: int = 0  # 1-based start line of the comment run


@dataclass
class ParsedFile:
    header: object = None  # AnnotationBlock or None
    tests: list = field(default_factory=list)


def _is_comment(line, prefix):
    stripped = line.lstrip()
    return stripped.startswith(prefix) and not stripped.startswith("////")


def _sorted_tests(parsed):
    return sorted(parsed.tests, key=lambda t: t.block_line)


def parse_text(text):
    """Parse one Rust file's text into a :class:`ParsedFile`.

    The first maximal ``//!`` run is the file header; every later
    maximal ``///`` run with at least one ``@tag`` becomes a test, in
    line order. Tagless runs are ignored.
    """
    lines = text.splitlines()
    parsed = ParsedFile()
    idx = 0
    while idx < len(lines):
        if _is_comment(lines[idx], "//!"):
            run = []
            j = idx
            while j < len(lines) and _is_comment(lines[j], "//!"):
                run.append(lines[j])
                j += 1
            if parsed.header is None:
                parsed.header = AnnotationBlock(
                    annotations=parse_block(run, "//!"), line=idx + 1
                )
            idx = j
            continue
        if _is_comment(lines[idx], "///"):
            run = []
            j = idx
            while j < len(lines) and _is_comment(lines[j], "///"):
                run.append(lines[j])
                j += 1
            annotations = parse_block(run, "///")
            if annotations:
                parsed.tests.append(
                    ParsedTest(annotations=dict(annotations), block_line=idx + 1)
                )
            idx = j
            continue
        idx += 1
    return parsed


def _is_py_comment(line):
    return line.lstrip().startswith("#")


def parse_python_text(text):
    """Parse one Python file's text into a :class:`ParsedFile`.

    The first maximal ``#`` run is the file header; every later ``#``
    run with at least one ``@tag`` becomes a test, in line order.
    Tagless runs are ignored.
    """
    lines = text.splitlines()
    parsed = ParsedFile()
    idx = 0
    while idx < len(lines):
        if _is_py_comment(lines[idx]):
            run = []
            j = idx
            while j < len(lines) and _is_py_comment(lines[j]):
                run.append(lines[j])
                j += 1
            if parsed.header is None:
                parsed.header = AnnotationBlock(
                    annotations=parse_block(run, "#"), line=idx + 1
                )
            else:
                annotations = parse_block(run, "#")
                if annotations:
                    parsed.tests.append(
                        ParsedTest(
                            annotations=dict(annotations), block_line=idx + 1
                        )
                    )
            idx = j
            continue
        idx += 1
    return parsed