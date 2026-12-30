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
