"""AsciiDoc rendering: one header fragment per top-level topic, one part per file."""

from .appendix import anchor_for


def _footnote(backings, base_url, embed=False, no_source_links=False):
    if no_source_links:
        return ""
    entries = []
    for backing in backings:
        if embed:
            entries.append(
                "link:#%s[✓]" % anchor_for(backing.path, backing.line)
            )
        elif base_url:
            entries.append(
                "`%s`: link:%s/%s#L%d[L%d]"
                % (backing.path, base_url, backing.path, backing.line, backing.line)
            )
        else:
            entries.append("`%s`: L%d" % (backing.path, backing.line))
    joined = "; ".join(entries)
    return joined if embed else "footnote:[%s]" % joined


def _description_block(description, un_cased, base_url, embed=False, no_source_links=False):
    if not un_cased:
        return description
    footnote = _footnote(un_cased, base_url, embed, no_source_links)
    if description.endswith("."):
        return description + footnote
    return description + "." + footnote


def render_header(topic, description):
    """Header fragment: the ``==`` heading and, when present, the description."""
    blocks = ["== %s" % topic]
    if description:
        blocks.append(description)
    return "\n\n".join(blocks) + "\n"


def render_part(part, base_url=None, embed=False, no_source_links=False):
    """Part fragment: one file's subtree under its top-level topic.

    Headings repeat per part at the topic's nesting depth (``===`` and
    deeper); the top-level topic's ``==`` heading lives in the header
    fragment only.
    """
    blocks = []
    for topic in part.topics:
        if topic.depth == 0:
            continue
        blocks.append("%s %s" % ("=" * (topic.depth + 2), topic.title))
        if topic.description:
            blocks.append(
                _description_block(
                    topic.description, topic.un_cased, base_url, embed, no_source_links
                )
            )
        elif topic.un_cased:
            footnote = _footnote(topic.un_cased, base_url, embed, no_source_links)
            if footnote:
                blocks.append(footnote)
        bullets = [
            "* %s%s" % (
                case if case.endswith(".") else case + ".",
                _footnote(topic.cases[case], base_url, embed, no_source_links),
            )
            for case in topic.cases  # source order
        ]
        if bullets:
            blocks.append("\n".join(bullets))
    return "\n\n".join(blocks) + "\n"