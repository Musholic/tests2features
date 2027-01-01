"""Shared annotation-block parsing core; see parsing.rust and parsing.python."""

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


def _verbatim(lines):
    """Join raw *lines* with newlines, trimming leading/trailing blanks."""
    return re.sub(r"\A\n+|\n+\Z", "", "\n".join(lines))


def _dedent_continuations(lines):
    """Strip the common leading indent from *lines*[1:].

    The first line is the ``@desc`` body (already stripped); continuation
    lines keep their relative indentation but lose the shared prefix, so an
    indented comment body emits clean AsciiDoc (same idea as the embedded
    listing dedent in :mod:`tests2features.appendix`).
    """
    rest = lines[1:]
    indents = [len(line) - len(line.lstrip()) for line in rest if line.strip()]
    if not indents:
        return lines
    cut = min(indents)
    return [lines[0]] + [line[cut:] if line.strip() else line for line in rest]


def parse_block(lines, prefix):
    """Parse one maximal run of *prefix* comment lines.

    A line with no ``@tag`` continues the previous tag; prose with no
    preceding tag is ignored. A repeated tag replaces the earlier value
    (last tag wins). ``@desc`` continuations are verbatim — raw comment
    text joined by newlines, blank lines kept as paragraph breaks —
    while every other tag joins continuations with a single space.
    """
    result = {}
    current = None
    desc_lines = []
    for line in lines:
        rest = _strip_comment(line, prefix)
        if rest is None:
            continue
        match = _TAG_RE.match(rest.strip())
        if match:
            tag = match.group(1)
            text = match.group(2).strip()
            if current == "desc":
                result["desc"] = _verbatim(_dedent_continuations(desc_lines))
            if tag == "desc":
                desc_lines = [text]
            else:
                result[tag] = normalize(text)
            current = tag
        elif current == "desc":
            # Verbatim continuation: strip only the comment prefix and one
            # optional space, keeping the line body's own indentation.
            body = rest[1:] if rest.startswith(" ") else rest
            desc_lines.append(body if body.strip() else "")
        elif current is not None and rest.strip():
            text = rest.strip()
            if result[current]:
                result[current] = normalize(result[current] + " " + text)
            else:
                result[current] = normalize(text)
    if current == "desc":
        result["desc"] = _verbatim(_dedent_continuations(desc_lines))
    return result


@dataclass
class AnnotationBlock:
    """One maximal run of comment lines, with its 1-based start line.

    ``level`` is the indentation column of the comment marker, uniform
    across the block; it defines topic nesting (see :mod:`tests2features.resolution`).
    """

    annotations: dict = field(default_factory=dict)
    line: int = 0
    level: int = 0

    def __getitem__(self, key):
        return self.annotations[key]


@dataclass
class ParsedTest:
    annotations: dict = field(default_factory=dict)
    block_line: int = 0  # 1-based start line of the comment run
    level: int = 0  # indentation column of the comment marker


@dataclass
class ParsedFile:
    header: object = None  # AnnotationBlock or None
    tests: list = field(default_factory=list)


def _sorted_tests(parsed):
    return sorted(parsed.tests, key=lambda t: t.block_line)


from . import python, rust

PARSERS = (rust, python)
"""Registered language parsers.

Adding a language is a one-file change: create a module with
``EXTENSIONS``, ``LANGUAGE`` and ``parse(text)``, then add it here.
"""


def parser_for(path):
    """The registered parser whose ``EXTENSIONS`` match *path*'s suffix.

    Returns None when no registered language owns the suffix.
    """
    for parser in PARSERS:
        if path.endswith(parser.EXTENSIONS):
            return parser
    return None
