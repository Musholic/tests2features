"""Template support: slugification, suggested templates, include parsing, diffs."""

import difflib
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
        ":toc:",
        "",
        "// Regenerating this file with --template-output overwrites it;",
        "// copy it before customising.",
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
    category falls back to after the last include overall; a template with
    no includes falls back to the end of the document.
    """
    category_of = {path: category for category, path in expected}
    include_lines = [
        idx
        for idx, line in enumerate(template_lines)
        if _INCLUDE_RE.match(line)
    ]
    positions = []
    for path in missing:
        category = category_of[path]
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


def diff_suggestion(template_text, expected, missing):
    """Unified diff inserting *missing* includes into *template_text*."""
    lines = template_text.splitlines()
    positions = _insertion_lines(lines, expected, missing)
    new_lines = list(lines)
    for order in range(len(missing) - 1, -1, -1):
        new_lines[positions[order]:positions[order]] = [
            "",
            "include::%s[]" % missing[order],
        ]
    return "\n".join(
        difflib.unified_diff(
            lines, new_lines, fromfile="template", tofile="template", lineterm=""
        )
    )


def relative_include_paths(fragment_paths, template_path):
    """Fragment paths as includes relative to the template's directory."""
    base = os.path.dirname(os.path.abspath(template_path))
    return [
        os.path.relpath(os.path.abspath(path), base).replace(os.sep, "/")
        for path in fragment_paths
    ]
