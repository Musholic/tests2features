"""Parsing of annotation blocks: ``//!``/``///`` for Rust, ``#`` for Python."""

import re
from dataclasses import dataclass, field

_TAG_RE = re.compile(r"^@([A-Za-z_][A-Za-z0-9_]*)\b\s*(.*)$")
_FN_RE = re.compile(
    r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*\("
)
_PY_TEST_RE = re.compile(r"^\s*def\s+(test_[A-Za-z0-9_]*)\s*\(")


def normalize(text):
    return re.sub(r"\s+", " ", text).strip()


def _norm_or_none(value):
    return normalize(value) if value else None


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
    name: str = ""
    fn_line: int = 0  # 1-based line of the fn definition
    block_line: int = 0  # 1-based start line of the attached block


@dataclass
class ParseError:
    line: int  # 1-based
    message: str


@dataclass
class ParsedFile:
    header: object = None  # AnnotationBlock or None
    tests: list = field(default_factory=list)
    errors: list = field(default_factory=list)  # ParseError, in line order


def _is_comment(line, prefix):
    stripped = line.lstrip()
    return stripped.startswith(prefix) and not stripped.startswith("////")


def _merged_annotations(header, test):
    merged = dict(header.annotations if header else {})
    merged.update(test.annotations)
    return merged


def _sorted_tests(parsed):
    return sorted(parsed.tests, key=lambda t: t.block_line or t.fn_line)


def _pending_header_flushes(header_ann):
    """Header descriptions with no companion tag, pending a fully-resolved test."""
    header_only_category_desc = (
        header_ann.get("category_desc") if not header_ann.get("category") else None
    )
    header_only_description = (
        header_ann.get("description") if not header_ann.get("feature") else None
    )
    return header_only_category_desc, header_only_description


def _feature_key(resolved):
    return (
        _norm_or_none(resolved.get("category")),
        _norm_or_none(resolved.get("subcategory")),
        _norm_or_none(resolved.get("feature")),
    )


def _find_fn(lines, start):
    """Return (name, 1-based line) of the fn following *start*, or None.

    Blank, comment and attribute lines are skipped; the first other
    line must be a ``fn``/``async fn``/``pub fn``/``pub async fn``.
    """
    for idx in range(start, len(lines)):
        line = lines[idx]
        if not line.strip() or line.lstrip().startswith("//") or line.lstrip().startswith("#["):
            continue
        match = _FN_RE.match(line)
        if match:
            return match.group(1), idx + 1
        return None
    return None


def _handle_test(lines, test_idx, block, block_line, parsed):
    """Record a ``#[test]`` at *test_idx*; *block* may be None/empty."""
    found = _find_fn(lines, test_idx + 1)
    if found is None:
        parsed.errors.append(
            ParseError(line=test_idx + 1, message="test without a parseable definition")
        )
        return
    if block:
        name, fn_line = found
        parsed.tests.append(
            ParsedTest(
                annotations=dict(block),
                name=name,
                fn_line=fn_line,
                block_line=block_line,
            )
        )
    # No (parseable) annotation block: the #[test] stays ignored.


def parse_text(text):
    """Parse one Rust file's text into a :class:`ParsedFile`."""
    lines = text.splitlines()
    parsed = ParsedFile()
    header_seen = False
    seen_test = False
    idx = 0
    while idx < len(lines):
        stripped = lines[idx].lstrip()
        if not header_seen and not seen_test and _is_comment(lines[idx], "//!"):
            run = []
            j = idx
            while j < len(lines) and _is_comment(lines[j], "//!"):
                run.append(lines[j])
                j += 1
            parsed.header = AnnotationBlock(
                annotations=parse_block(run, "//!"), line=idx + 1
            )
            header_seen = True
            idx = j
            continue
        if _is_comment(lines[idx], "///"):
            run = []
            j = idx
            while j < len(lines) and _is_comment(lines[j], "///"):
                run.append(lines[j])
                j += 1
            annotations = parse_block(run, "///")
            if j < len(lines) and lines[j].lstrip().startswith("#[test]"):
                seen_test = True
                _handle_test(lines, j, annotations, idx + 1, parsed)
                idx = j + 1
            else:
                if annotations:
                    parsed.errors.append(
                        ParseError(
                            line=idx + 1,
                            message="annotation block is not directly above a test",
                        )
                    )
                idx = j
            continue
        if stripped.startswith("#[test]"):
            seen_test = True
            _handle_test(lines, idx, None, 0, parsed)
            idx += 1
            continue
        idx += 1
    return parsed


def _is_py_comment(line):
    return line.lstrip().startswith("#")


def _is_py_decorator(line):
    return line.lstrip().startswith("@")


def _record_py_test(lines, def_idx, block, block_line, parsed):
    """Record the ``def test_`` at *def_idx*; *block* may be None/empty."""
    match = _PY_TEST_RE.match(lines[def_idx])
    if match is None:
        parsed.errors.append(
            ParseError(line=def_idx + 1, message="test without a parseable definition")
        )
        return
    if block:
        parsed.tests.append(
            ParsedTest(
                annotations=dict(block),
                name=match.group(1),
                fn_line=def_idx + 1,
                block_line=block_line,
            )
        )
    # No (parseable) annotation block: the def test_ stays ignored.


def parse_python_text(text):
    """Parse one Python file's text into a :class:`ParsedFile`."""
    lines = text.splitlines()
    parsed = ParsedFile()
    header_seen = False
    seen_test = False
    idx = 0
    while idx < len(lines):
        if idx == 0 and _is_py_comment(lines[idx]):
            run = []
            j = idx
            while j < len(lines) and _is_py_comment(lines[j]):
                run.append(lines[j])
                j += 1
            parsed.header = AnnotationBlock(
                annotations=parse_block(run, "#"), line=idx + 1
            )
            header_seen = True
            idx = j
            continue
        if _is_py_comment(lines[idx]):
            run = []
            j = idx
            while j < len(lines) and _is_py_comment(lines[j]):
                run.append(lines[j])
                j += 1
            annotations = parse_block(run, "#")
            k = j
            while k < len(lines) and (
                not lines[k].strip() or _is_py_decorator(lines[k])
            ):
                k += 1
            if k < len(lines) and lines[k].lstrip().startswith("def test_"):
                seen_test = True
                _record_py_test(lines, k, annotations, idx + 1, parsed)
                idx = k + 1
            else:
                if annotations:
                    parsed.errors.append(
                        ParseError(
                            line=idx + 1,
                            message="annotation block is not directly above a test",
                        )
                    )
                idx = j
            continue
        idx += 1
    return parsed
