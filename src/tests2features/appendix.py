"""Test sources appendix: per-file GitHub link plus anchored listings per backing test."""

import textwrap


def trim_listing(lines):
    """Listing text: blank lines trimmed at both ends, then shared indent dedented.

    Relative indentation inside a test is preserved; zero-indent listings
    come back unchanged.
    """
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return textwrap.dedent("\n".join(lines))


def anchor_for(path, line):
    """Document-unique block anchor for one backing test's listing.

    Path slashes become hyphens so the anchor survives URL fragments;
    the line number keeps anchors distinct within a file.
    """
    return "src-%s-%d" % (path.replace("/", "-"), line)


def test_ranges(lines, parsed):
    """(test, start, end) per detected test, 1-based inclusive line ranges.

    A range starts at the first line of the test's annotation block and
    ends on the line before the next detected test's annotation block in
    the same file; the last test's range runs to end of file. Detected
    tests include non-backing ones, so ranges never overlap.
    """
    tests = sorted(parsed.tests, key=lambda t: t.block_line)
    ranges = []
    for index, test in enumerate(tests):
        start = test.block_line
        end = (
            tests[index + 1].block_line - 1
            if index + 1 < len(tests)
            else len(lines)
        )
        ranges.append((test, start, end))
    return ranges


def render_appendix(files, base_url=None):
    """Appendix fragment: per file, its GitHub link then anchored listings.

    *files*: ordered ``(path, listings)`` with listings a list of
    ``(anchor, language, text)``.
    """
    blocks = ["== Test sources"]
    for path, listings in files:
        blocks.append("=== %s" % path)
        if base_url:
            blocks.append("link:%s/%s[%s]" % (base_url, path, path))
        for anchor, language, text in listings:
            blocks.append(
                "[[%s]]\n[source,%s]\n----\n%s\n----" % (anchor, language, text)
            )
    return "\n\n".join(blocks) + "\n"
