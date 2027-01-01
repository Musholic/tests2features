"""AsciiDoc rendering: one fragment per topic at every level of the chain."""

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


def _case_bullets(cases, base_url, embed, no_source_links):
    return "\n".join(
        "* %s%s" % (
            case if case.endswith(".") else case + ".",
            _footnote(cases[case], base_url, embed, no_source_links),
        )
        for case in cases  # source order
    )


def render_topic(title, depth, description=None, cases=None, un_cased=None,
                 base_url=None, embed=False, no_source_links=False):
    """One topic's fragment: its heading at its nesting depth (``==`` at
    depth 0), its description, and its own cases as bullets."""
    blocks = ["%s %s" % ("=" * (depth + 2), title)]
    if description:
        blocks.append(
            _description_block(description, un_cased, base_url, embed, no_source_links)
        )
    elif un_cased:
        footnote = _footnote(un_cased, base_url, embed, no_source_links)
        if footnote:
            blocks.append(footnote)
    if cases:
        blocks.append(_case_bullets(cases, base_url, embed, no_source_links))
    return "\n\n".join(blocks) + "\n"
