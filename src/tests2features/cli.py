"""CLI entry point: positional inputs, ``--output-dir``, template flags, ``--base-url``."""

import argparse
import os
import shutil
import sys

from . import appendix, discovery, parsing, rendering, resolution, template, validation


def _appendix_fragment(parts, parsed_files, sources, base_url):
    """Appendix fragment content, or None when no file has backing tests.

    One entry per source file with backing tests: the file's GitHub link,
    then one anchored listing per backing test over its detected-test range.
    """
    parsed_by_path = {rel: parsed for rel, parsed in parsed_files}
    backings_by_file = {}
    for part in parts:
        backings = backings_by_file.setdefault(part.path, [])
        seen = set()
        for feature in part.features:
            for group in list(feature.cases.values()) + [feature.un_cased]:
                for backing in group:
                    if backing.name not in seen:
                        seen.add(backing.name)
                        backings.append(backing)
    files = []
    for path in sorted(backings_by_file):
        lines = sources[path].splitlines()
        ranges = {
            test.fn_line: (start, end)
            for test, start, end in appendix.test_ranges(lines, parsed_by_path[path])
        }
        listings = []
        for backing in sorted(backings_by_file[path], key=lambda b: b.fn_line):
            start, end = ranges[backing.fn_line]
            language = "python" if discovery.is_python(path) else "rust"
            listings.append((
                appendix.anchor_for(path, backing.name, backing.fn_line),
                language,
                "\n".join(lines[start - 1:end]),
            ))
        files.append((path, listings))
    if not files:
        return None
    return appendix.render_appendix(files, base_url)


def _fragments(category_order, category_descs, parts, base_url, embed=False):
    """(output-relative fragment path, content, category) per header and part.

    Ordered by category (first-seen discovery order), header before its
    parts, parts in file discovery order.
    """
    fragments = []
    for category in category_order:
        category_parts = [part for part in parts if part.category == category]
        if not category_parts:
            continue
        slug = template.slugify(category)
        fragments.append((
            "generated/%s/header.adoc" % slug,
            rendering.render_header(category, category_descs.get(category)),
            category,
        ))
        for part in category_parts:
            stem = part.path
            for suffix in (".rs", ".py"):
                if stem.endswith(suffix):
                    stem = stem[: -len(suffix)]
                    break
            fragments.append((
                "generated/%s/%s.adoc" % (slug, stem),
                rendering.render_part(part, base_url=base_url, embed=embed),
                part.category,
            ))
    return fragments


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tests2features")
    parser.add_argument("inputs", nargs="+", help="directories or file patterns")
    parser.add_argument(
        "--output-dir", default="docs", help="fragment output directory"
    )
    parser.add_argument("--base-url", default=None, help="repository base URL")
    parser.add_argument(
        "--embed-source",
        action="store_true",
        help="embed test sources in an appendix and anchor-link footnotes",
    )
    parser.add_argument(
        "--template",
        default=None,
        help="template to update in place (default: {output-dir}/template.adoc)",
    )
    args = parser.parse_args(argv)
    if args.base_url:
        args.base_url = args.base_url.rstrip("/")

    parsed_files = []
    sources = {}
    for path in discovery.discover(args.inputs):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        parsed = (
            parsing.parse_python_text(text)
            if discovery.is_python(path)
            else parsing.parse_text(text)
        )
        rel_path = discovery.relative_posix(path)
        parsed_files.append((rel_path, parsed))
        sources[rel_path] = text

    errors = []
    for rel_path, parsed in parsed_files:
        errors.extend(
            (rel_path, error.line, error.message) for error in parsed.errors
        )
    errors.extend(validation.validate_files(parsed_files))
    if errors:
        for path, line, message in sorted(errors, key=lambda e: (e[0], e[1])):
            print("%s:%s: %s" % (path, line, message), file=sys.stderr)
        return 1

    category_order, category_descs, parts = resolution.resolve_files(parsed_files)
    fragments = _fragments(
        category_order, category_descs, parts, args.base_url, args.embed_source
    )
    if args.embed_source:
        appendix_content = _appendix_fragment(parts, parsed_files, sources, args.base_url)
        if appendix_content is not None:
            fragments.append(("generated/test-sources.adoc", appendix_content, None))

    template_path = args.template or os.path.join(args.output_dir, "template.adoc")
    include_paths = template.relative_include_paths(
        [os.path.join(args.output_dir, path) for path, _c, _cat in fragments],
        template_path,
    )

    if os.path.exists(template_path):
        with open(template_path, encoding="utf-8") as handle:
            template_text = handle.read()
        actual = template.parse_includes(template_text)
        stale = [p for p in actual if p not in include_paths]
        duplicates = sorted({p for p in actual if actual.count(p) > 1})
        if stale or duplicates:
            if stale:
                print("template has stale includes:", file=sys.stderr)
                for path in stale:
                    print("  %s" % path, file=sys.stderr)
            if duplicates:
                print("template has duplicate includes:", file=sys.stderr)
                for path in duplicates:
                    print("  %s" % path, file=sys.stderr)
            return 1
        missing = [p for p in include_paths if p not in actual]
        if missing:
            expected = list(zip(
                [_cat for _path, _content, _cat in fragments], include_paths
            ))
            template_text = template.insert_missing_includes(
                template_text, expected, missing
            )
    else:
        template_text = template.suggested_template(include_paths)

    generated_dir = os.path.join(args.output_dir, "generated")
    if os.path.isdir(generated_dir):
        for name in os.listdir(generated_dir):
            stale_path = os.path.join(generated_dir, name)
            if os.path.isdir(stale_path):
                shutil.rmtree(stale_path)
            else:
                os.remove(stale_path)

    for path, content, _cat in fragments:
        target = os.path.join(args.output_dir, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    os.makedirs(os.path.dirname(template_path) or ".", exist_ok=True)
    with open(template_path, "w", encoding="utf-8", newline="") as handle:
        handle.write(template_text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
