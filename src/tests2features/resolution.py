"""Resolution: per-file contributions, aggregated into categories and parts.

Each parsed file is resolved independently: features and cases stay in
source (block-line) order inside a part, deduplication is local to the
file, and no features merge across files. Category descriptions for the
shared header are first-seen in sorted discovery order.
"""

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
class Part:
    """One source file's features under one category, in source order."""

    category: str
    path: str  # POSIX, relative to cwd
    features: list = field(default_factory=list)  # [Feature], source order


@dataclass
class FileResolution:
    category_descs: dict = field(default_factory=dict)  # category -> description
    parts: dict = field(default_factory=dict)  # category -> Part


def resolve_file(rel_path, parsed):
    """Resolve one parsed file into per-category parts. Independent of other files."""
    header_ann = parsed.header.annotations if parsed.header else {}
    category_descs = {}
    # Feature title -> description from a header that names the feature but
    # not its category; identity is unknown until a test resolves it.
    pending_feature_desc = {}
    first_feature_desc = {}  # (category, subcategory, title) -> description, within file
    parts = {}

    if header_ann.get("category") and header_ann.get("category_desc"):
        category_descs.setdefault(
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
    seen_test_names = set()
    for test in _sorted_tests(parsed):
        if test.name in seen_test_names:
            continue  # duplicate backing tests deduplicate within the file
        seen_test_names.add(test.name)
        resolved = _merged_annotations(parsed.header, test)
        if (
            header_only_category_desc
            and not category_desc_flushed
            and resolved.get("category")
        ):
            category_descs.setdefault(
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
                _feature_key(resolved),
                normalize(header_only_description),
            )
            description_flushed = True
        if not resolved.get("feature") or not resolved.get("category"):
            continue
        category_name, subcategory, title = _feature_key(resolved)
        if test.annotations.get("category_desc"):
            category_descs.setdefault(
                category_name, normalize(test.annotations["category_desc"])
            )
        part = parts.get(category_name)
        if part is None:
            part = Part(category=category_name, path=rel_path)
            parts[category_name] = part
        feature_key = (subcategory, title)
        desc_key = (category_name, subcategory, title)
        feature = None
        for existing in part.features:
            if (existing.subcategory, existing.title) == feature_key:
                feature = existing
                break
        if feature is None:
            feature = Feature(title=title, subcategory=subcategory)
            part.features.append(feature)
        if test.annotations.get("description"):
            first_feature_desc.setdefault(
                desc_key, normalize(test.annotations["description"])
            )
        if feature.description is None:
            if desc_key in first_feature_desc:
                feature.description = first_feature_desc[desc_key]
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
    for part in parts.values():
        for feature in part.features:
            for backings in feature.cases.values():
                backings.sort(key=lambda b: b.fn_line)
            feature.un_cased.sort(key=lambda b: b.fn_line)
    return FileResolution(category_descs=category_descs, parts=parts)


def resolve_files(parsed_files):
    """*parsed_files*: iterable of ``(rel_posix_path, ParsedFile)``.

    Returns ``(category_order, category_descs, parts)``: categories in
    first-seen sorted-discovery order, their shared descriptions, and the
    parts (grouped by category, files in discovery order).
    """
    category_order = []
    category_descs = {}
    parts = []
    seen_parts = set()
    for rel_path, parsed in sorted(parsed_files, key=lambda item: item[0]):
        resolution = resolve_file(rel_path, parsed)
        for category, description in resolution.category_descs.items():
            category_descs.setdefault(category, description)
        for category, part in resolution.parts.items():
            if category not in category_order:
                category_order.append(category)
            key = (category, rel_path)
            if key in seen_parts:
                continue
            seen_parts.add(key)
            parts.append(part)
    return category_order, category_descs, parts
