"""Template support: slugification, template creation, include parsing, in-place insertion."""

import os
import re

_INCLUDE_RE = re.compile(r"^include::(\S+)\[")


def slugify(text):
    """Lowercase; spaces/underscores to hyphens; other non-alphanumerics dropped; repeated hyphens collapsed."""
    text = text.lower()
    text = re.sub(r"[\s_]+", "-", text)
    text = re.sub(r"[^a-z0-9-]+", "", text)
    return re.sub(r"-{2,}", "-", text)


def suggested_template(include_paths):
    """Document header plus one ``include::`` line per path, blank-line separated."""
    lines = [
        "= Feature catalog",
        ":toc: preamble",
        ":source-highlighter: highlight.js",
        "",
        "// The generator updates this file in place, adding missing",
        "// includes; your reordering is preserved.",
        "",
    ]
    for index, path in enumerate(include_paths):
        if index:
            lines.append("")
        lines.append("include::%s[]" % path)
    return "\n".join(lines) + "\n"


def parse_includes(template_text):
    """Include paths from ``include::`` directives, in template order."""
    paths = []
    for line in template_text.splitlines():
        match = _INCLUDE_RE.match(line)
        if match:
            paths.append(match.group(1))
    return paths


def _insertion_lines(template_lines, expected, missing):
    """Line indices at which each missing include is inserted, in *missing* order.

    *expected*: ordered ``(category, path)`` pairs for this run's includes.
    Anchors are the last existing include of the same category; a brand-new
    category falls back to after the last include overall. Trailing
    includes (category ``None``: test-sources, then revision) go last: at
    the end of the document, or before an existing trailing include that
    belongs after them.
    """
    category_of = {path: category for category, path in expected}
    rank_of = {path: rank for rank, (_category, path) in enumerate(expected)}
    include_lines = [
        idx
        for idx, line in enumerate(template_lines)
        if _INCLUDE_RE.match(line)
    ]
    positions = []
    for path in missing:
        category = category_of[path]
        if category is None:
            later = [
                idx
                for idx in include_lines
                if category_of.get(
                    _INCLUDE_RE.match(template_lines[idx]).group(1)
                )
                is None
                and rank_of[_INCLUDE_RE.match(template_lines[idx]).group(1)]
                > rank_of[path]
            ]
            positions.append(min(later) if later else len(template_lines))
            continue
        anchors = [
            idx
            for idx in include_lines
            if category_of.get(_INCLUDE_RE.match(template_lines[idx]).group(1))
            == category
        ]
        if anchors:
            positions.append(max(anchors) + 1)
        elif include_lines:
            positions.append(max(include_lines) + 1)
        else:
            positions.append(len(template_lines))
    return positions


def insert_missing_includes(template_text, expected, missing):
    """*template_text* with each *missing* include inserted at its anchor, blank-line separated."""
    lines = template_text.splitlines()
    positions = _insertion_lines(lines, expected, missing)
    new_lines = list(lines)
    for order in range(len(missing) - 1, -1, -1):
        new_lines[positions[order]:positions[order]] = [
            "",
            "include::%s[]" % missing[order],
        ]
    return "\n".join(new_lines) + "\n"


def flatten(template_text, contents_by_include):
    """*template_text* with every ``include::`` line replaced by its fragment content.

    *contents_by_include* maps include paths (as written in the template) to
    fragment text; the result has no ``include::`` lines left.
    """
    lines = []
    for line in template_text.splitlines():
        match = _INCLUDE_RE.match(line)
        if match:
            lines.extend(contents_by_include[match.group(1)].rstrip("\n").splitlines())
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def relative_include_paths(fragment_paths, template_path):
    """Fragment paths as includes relative to the template's directory."""
    base = os.path.dirname(os.path.abspath(template_path))
    return [
        os.path.relpath(os.path.abspath(path), base).replace(os.sep, "/")
        for path in fragment_paths
    ]
