"""AsciiDoc rendering: one header fragment per top-level topic, one part per file."""

from .appendix import anchor_for


def _footnote(backings, base_url, embed=False):
    entries = []
    for backing in backings:
        if embed:
            entries.append(
                "link:#%s[✓]"
                % anchor_for(backing.path, backing.name, backing.fn_line)
            )
        elif base_url:
            entries.append(
                "`%s`: link:%s/%s#L%d[`%s`]"
                % (backing.path, base_url, backing.path, backing.fn_line, backing.name)
            )
        else:
            entries.append("`%s`: `%s`" % (backing.path, backing.name))
    joined = "; ".join(entries)
    return joined if embed else "footnote:[%s]" % joined


def _description_block(description, un_cased, base_url, embed=False):
    if not un_cased:
        return description
    footnote = _footnote(un_cased, base_url, embed)
    if description.endswith("."):
        return description + footnote
    return description + "." + footnote


def render_header(topic, description):
    """Header fragment: the ``==`` heading and, when present, the description."""
    blocks = ["== %s" % topic]
    if description:
        blocks.append(description)
    return "\n\n".join(blocks) + "\n"


def render_part(part, base_url=None, embed=False):
    """Part fragment: one file's topic chain, in chain order.

    Headings repeat per part at the topic's chain depth (``===`` and
    deeper); the top-level topic's ``==`` heading lives in the header
    fragment only.
    """
    blocks = []
    for depth, topic in enumerate(part.topics):
        if depth == 0:
            continue
        blocks.append("%s %s" % ("=" * (depth + 2), topic.title))
        if topic.description:
            blocks.append(
                _description_block(
                    topic.description, topic.un_cased, base_url, embed
                )
            )
        elif topic.un_cased:
            blocks.append(_footnote(topic.un_cased, base_url, embed))
        bullets = [
            "* %s%s" % (
                case if case.endswith(".") else case + ".",
                _footnote(topic.cases[case], base_url, embed),
            )
            for case in topic.cases  # source order
        ]
        if bullets:
            blocks.append("\n".join(bullets))
    return "\n\n".join(blocks) + "\n"