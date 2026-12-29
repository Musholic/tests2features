"""Test sources appendix: per-file GitHub link plus anchored listings per backing test."""


def anchor_for(path, name, fn_line):
    """Document-unique block anchor for one backing test's listing.

    Path slashes become hyphens so the anchor survives URL fragments;
    the line number keeps anchors distinct when one file repeats a test
    name.
    """
    return "src-%s-%s-%d" % (path.replace("/", "-"), name, fn_line)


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
