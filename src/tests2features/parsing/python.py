"""Python annotation parsing: ``#`` comment blocks."""

from . import AnnotationBlock, ParsedFile, ParsedTest, parse_block

EXTENSIONS = (".py",)
LANGUAGE = "python"


def _is_py_comment(line):
    return line.lstrip().startswith("#")


def parse(text):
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
            level = len(lines[idx]) - len(lines[idx].lstrip())
            if parsed.header is None:
                parsed.header = AnnotationBlock(
                    annotations=parse_block(run, "#"), line=idx + 1, level=level
                )
            else:
                annotations = parse_block(run, "#")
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