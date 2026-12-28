"""AsciiDoc rendering with adaptive headings."""

from .resolution import ordered_features


def _footnote(backings, base_url):
    entries = []
    for backing in backings:
        if base_url:
            base = base_url.rstrip("/")
            entries.append(
                "`%s`: link:%s/%s#L%d[`%s`]"
                % (backing.path, base, backing.path, backing.fn_line, backing.name)
            )
        else:
            entries.append("`%s`: `%s`" % (backing.path, backing.name))
    return "footnote:[%s]" % "; ".join(entries)


def _description_block(description, un_cased, base_url):
    if not un_cased:
        return description
    footnote = _footnote(un_cased, base_url)
    if description.endswith("."):
        return description + footnote
    return description + "." + footnote


def render(categories, base_url=None):
    """Render categories to AsciiDoc. Empty input -> ``""`` (0 bytes)."""
    blocks = []
    for category in categories:
        blocks.append("== %s" % category.name)
        if category.description:
            blocks.append(category.description)
        last_subcategory = object()
        for subcategory, feature in ordered_features(category):
            if subcategory is not None and subcategory != last_subcategory:
                blocks.append("=== %s" % subcategory)
                last_subcategory = subcategory
            level = "=== " if subcategory is None else "==== "
            blocks.append(level + feature.title)
            if feature.description:
                blocks.append(
                    _description_block(feature.description, feature.un_cased, base_url)
                )
            elif feature.un_cased:
                blocks.append(_footnote(feature.un_cased, base_url))
            bullets = [
                "* %s%s" % (
                    case if case.endswith(".") else case + ".",
                    _footnote(feature.cases[case], base_url),
                )
                for case in sorted(feature.cases)
            ]
            if bullets:
                blocks.append("\n".join(bullets))
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"
