"""Unconditional validation over parsed files.

Validation iterates parsed files in sorted path order, tests within a
file in block-line order. Resolved values merge the header with the
test's own block (own wins); only *own* values count for dangling and
conflict occurrences, so inheriting a header field is not a second
occurrence. Header occurrences come before a file's test blocks; a
header value with no companion tag is recorded against the first test
in that file resolving the corresponding category or feature. The
first-seen value wins; a differing later occurrence is a conflict at
that later block's line.
"""

from .parsing import (
    _feature_key,
    _merged_annotations,
    _pending_header_flushes,
    _sorted_tests,
    normalize,
)


def _record_first(seen, key, value, errors, path, line, message):
    if key in seen and seen[key] != value:
        errors.append((path, line, message))
    else:
        seen.setdefault(key, value)


def validate_files(parsed_files):
    """*parsed_files*: iterable of ``(rel_posix_path, ParsedFile)``.

    Return ``[(path, line, message)]`` sorted by path then line.
    Parse-level errors are reported separately by the parser.
    """
    errors = []
    ordered = sorted(parsed_files, key=lambda item: item[0])
    # Feature identity -> (first backing (path, line), any description seen)
    identities = {}
    category_desc_first = {}
    description_first = {}
    # Feature title -> (description, header path, header line) from a header
    # that names the feature but not its category; recorded once the first
    # fully-resolved test of that feature appears.
    pending_feature_desc = {}

    for rel_path, parsed in ordered:
        header_ann = parsed.header.annotations if parsed.header else {}
        if header_ann.get("category") and header_ann.get("category_desc"):
            _record_first(
                category_desc_first,
                normalize(header_ann["category"]),
                normalize(header_ann["category_desc"]),
                errors,
                rel_path,
                parsed.header.line,
                'conflicting @category_desc for category "%s"'
                % normalize(header_ann["category"]),
            )
        if header_ann.get("feature") and header_ann.get("description"):
            if header_ann.get("category"):
                _record_first(
                    description_first,
                    _feature_key(header_ann),
                    normalize(header_ann["description"]),
                    errors,
                    rel_path,
                    parsed.header.line,
                    'conflicting @description for feature "%s"'
                    % normalize(header_ann["feature"]),
                )
            else:
                pending_feature_desc.setdefault(
                    normalize(header_ann["feature"]),
                    (normalize(header_ann["description"]), rel_path, parsed.header.line),
                )
        header_only_category_desc, header_only_description = _pending_header_flushes(
            header_ann
        )
        category_desc_flushed = False
        description_flushed = False
        header_desc_flushed = False

        for test in _sorted_tests(parsed):
            resolved = _merged_annotations(parsed.header, test)
            if (
                header_only_category_desc
                and not category_desc_flushed
                and resolved.get("category")
            ):
                category = normalize(resolved["category"])
                _record_first(
                    category_desc_first,
                    category,
                    normalize(header_only_category_desc),
                    errors,
                    rel_path,
                    parsed.header.line,
                    'conflicting @category_desc for category "%s"' % category,
                )
                category_desc_flushed = True
            if (
                header_only_description
                and not description_flushed
                and resolved.get("feature")
                and resolved.get("category")
            ):
                _record_first(
                    description_first,
                    _feature_key(resolved),
                    normalize(header_only_description),
                    errors,
                    rel_path,
                    parsed.header.line,
                    'conflicting @description for feature "%s"'
                    % normalize(resolved["feature"]),
                )
                description_flushed = True
            if resolved.get("feature") and resolved.get("category"):
                title = normalize(resolved["feature"])
                if title in pending_feature_desc:
                    desc, desc_path, desc_line = pending_feature_desc.pop(title)
                    _record_first(
                        description_first,
                        _feature_key(resolved),
                        desc,
                        errors,
                        desc_path,
                        desc_line,
                        'conflicting @description for feature "%s"' % title,
                    )
                    header_desc_flushed = True
            category, _subcategory, feature = _feature_key(resolved)
            if feature and not category:
                errors.append(
                    (rel_path, test.block_line,
                     'feature "%s" has no resolved category' % feature)
                )
            if feature:
                identity = _feature_key(resolved)
                entry = identities.setdefault(
                    identity, ((rel_path, test.block_line), False)
                )
                if resolved.get("description") or header_desc_flushed:
                    identities[identity] = (entry[0], True)
            if not feature:
                for tag in ("category", "description", "case"):
                    if test.annotations.get(tag):
                        errors.append(
                            (rel_path, test.block_line,
                             "dangling @%s without a resolved feature" % tag)
                        )
            if test.annotations.get("category_desc") and category:
                _record_first(
                    category_desc_first,
                    category,
                    normalize(test.annotations["category_desc"]),
                    errors,
                    rel_path,
                    test.block_line,
                    'conflicting @category_desc for category "%s"' % category,
                )
            if test.annotations.get("description") and feature:
                _record_first(
                    description_first,
                    _feature_key(resolved),
                    normalize(test.annotations["description"]),
                    errors,
                    rel_path,
                    test.block_line,
                    'conflicting @description for feature "%s"' % feature,
                )

    for identity, ((path, line), has_description) in identities.items():
        if not has_description:
            errors.append(
                (path, line, 'feature "%s" has no description' % identity[2])
            )
    return sorted(errors, key=lambda e: (e[0], e[1]))
