"""Resolution (header inheritance) and grouping into categories."""

from dataclasses import dataclass, field

from .parsing import (
    _feature_key,
    _merged_annotations,
    _pending_header_flushes,
    _sorted_tests,
    normalize,
)


@dataclass
class BackingTest:
    path: str  # POSIX, relative to cwd
    name: str
    fn_line: int


@dataclass
class Feature:
    title: str
    subcategory: object = None
    description: object = None
    cases: dict = field(default_factory=dict)  # case text -> [BackingTest]
    un_cased: list = field(default_factory=list)


@dataclass
class Category:
    name: str
    description: object = None
    features: dict = field(default_factory=dict)  # (subcategory-or-None, title) -> Feature


def resolve_files(parsed_files):
    """*parsed_files*: iterable of ``(rel_posix_path, ParsedFile)``.

    Returns categories sorted by name, with features grouped by
    (subcategory, title).
    """
    categories = {}
    seen = set()
    first_category_desc = {}
    first_feature_desc = {}
    # Feature title -> description from a header that names the feature but
    # not its category; identity is unknown until a test resolves it.
    pending_feature_desc = {}
    for rel_path, parsed in sorted(parsed_files, key=lambda item: item[0]):
        header_ann = parsed.header.annotations if parsed.header else {}
        if header_ann.get("category") and header_ann.get("category_desc"):
            first_category_desc.setdefault(
                normalize(header_ann["category"]),
                normalize(header_ann["category_desc"]),
            )
        if (
            header_ann.get("feature")
            and header_ann.get("description")
            and not header_ann.get("category")
        ):
            pending_feature_desc.setdefault(
                normalize(header_ann["feature"]),
                normalize(header_ann["description"]),
            )
        header_only_category_desc, header_only_description = _pending_header_flushes(
            header_ann
        )
        category_desc_flushed = False
        description_flushed = False
        for test in _sorted_tests(parsed):
            resolved = _merged_annotations(parsed.header, test)
            if (
                header_only_category_desc
                and not category_desc_flushed
                and resolved.get("category")
            ):
                first_category_desc.setdefault(
                    normalize(resolved["category"]),
                    normalize(header_only_category_desc),
                )
                category_desc_flushed = True
            if (
                header_only_description
                and not description_flushed
                and resolved.get("feature")
                and resolved.get("category")
            ):
                first_feature_desc.setdefault(
                    _feature_key(resolved), normalize(header_only_description)
                )
                description_flushed = True
            if not resolved.get("feature") or not resolved.get("category"):
                continue
            dedupe_key = (rel_path, test.name)
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            category_name, subcategory, title = _feature_key(resolved)
            if test.annotations.get("category_desc"):
                first_category_desc.setdefault(
                    category_name, normalize(test.annotations["category_desc"])
                )
            category = categories.setdefault(
                category_name, Category(name=category_name)
            )
            if category.description is None:
                if category_name in first_category_desc:
                    category.description = first_category_desc[category_name]
                elif resolved.get("category_desc"):
                    category.description = normalize(resolved["category_desc"])
            feature_key = (category_name, subcategory, title)
            if test.annotations.get("description"):
                first_feature_desc.setdefault(
                    feature_key, normalize(test.annotations["description"])
                )
            feature = category.features.get((subcategory, title))
            if feature is None:
                feature = Feature(title=title, subcategory=subcategory)
                category.features[(subcategory, title)] = feature
            if feature.description is None:
                if feature_key in first_feature_desc:
                    feature.description = first_feature_desc[feature_key]
                elif title in pending_feature_desc:
                    feature.description = pending_feature_desc[title]
                elif resolved.get("description"):
                    feature.description = normalize(resolved["description"])
            backing = BackingTest(path=rel_path, name=test.name, fn_line=test.fn_line)
            case = normalize(resolved["case"]) if resolved.get("case") else None
            if case:
                feature.cases.setdefault(case, []).append(backing)
            else:
                feature.un_cased.append(backing)
    result = []
    for name in sorted(categories):
        category = categories[name]
        _sort_backing(category)
        result.append(category)
    return result


def _sort_backing(category):
    for feature in category.features.values():
        for backings in feature.cases.values():
            backings.sort(key=lambda b: (b.path, b.fn_line))
        feature.un_cased.sort(key=lambda b: (b.path, b.fn_line))


def ordered_features(category):
    """Direct features first (sorted), then subcategories sorted."""
    direct = sorted(
        (f for (sub, _t), f in category.features.items() if sub is None),
        key=lambda f: f.title,
    )
    subs = sorted(
        {sub for (sub, _t) in category.features if sub is not None}
    )
    grouped = []
    for feature in direct:
        grouped.append((None, feature))
    for sub in subs:
        for feature in sorted(
            (f for (s, _t), f in category.features.items() if s == sub),
            key=lambda f: f.title,
        ):
            grouped.append((sub, feature))
    return grouped
