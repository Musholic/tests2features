"""Rust annotation parsing: ``//!`` file headers and ``///`` test blocks."""

from . import AnnotationBlock, ParsedFile, ParsedTest, parse_block

EXTENSIONS = (".rs",)
LANGUAGE = "rust"


def _is_comment(line, prefix):
    stripped = line.lstrip()
    return stripped.startswith(prefix) and not stripped.startswith("////")


def parse(text):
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
            level = len(lines[idx]) - len(lines[idx].lstrip())
            if parsed.header is None:
                parsed.header = AnnotationBlock(
                    annotations=parse_block(run, "//!"), line=idx + 1, level=level
                )
            idx = j
            continue
        if _is_comment(lines[idx], "///"):
            run = []
            j = idx
            while j < len(lines) and _is_comment(lines[j], "///"):
                run.append(lines[j])
                j += 1
            level = len(lines[idx]) - len(lines[idx].lstrip())
            annotations = parse_block(run, "///")
            if annotations:
                parsed.tests.append(
                    ParsedTest(
                        annotations=dict(annotations), block_line=idx + 1,
                        level=level,
                    )
                )
            idx = j
            continue
        idx += 1
    return parsed