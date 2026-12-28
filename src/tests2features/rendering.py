"""AsciiDoc rendering: one header fragment per category, one part per file."""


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


def render_header(category, description):
    """Header fragment: the ``==`` heading and, when present, the description."""
    blocks = ["== %s" % category]
    if description:
        blocks.append(description)
    return "\n\n".join(blocks) + "\n"


def render_part(part, base_url=None):
    """Part fragment: one file's features under one category, in source order."""
    blocks = []
    last_subcategory = object()
    for feature in part.features:
        if feature.subcategory is not None and feature.subcategory != last_subcategory:
            blocks.append("=== %s" % feature.subcategory)
        last_subcategory = feature.subcategory
        level = "=== " if feature.subcategory is None else "==== "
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
            for case in feature.cases  # source order
        ]
        if bullets:
            blocks.append("\n".join(bullets))
    return "\n\n".join(blocks) + "\n"
