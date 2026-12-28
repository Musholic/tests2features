"""CLI entry point: positional inputs, ``--output-dir``, template flags, ``--base-url``."""

import argparse
import os
import sys

from . import discovery, parsing, rendering, resolution, template, validation


def _fragments(category_order, category_descs, parts, base_url):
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
            "%s/header.adoc" % slug,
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
                "%s/%s.adoc" % (slug, stem),
                rendering.render_part(part, base_url=base_url),
                part.category,
            ))
    return fragments


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tests2features")
    parser.add_argument("inputs", nargs="+", help="directories or file patterns")
    parser.add_argument("--output-dir", required=True, help="fragment output directory")
    parser.add_argument("--base-url", default=None, help="repository base URL")
    templates = parser.add_mutually_exclusive_group()
    templates.add_argument("--template", help="check an existing template")
    templates.add_argument(
        "--template-output", help="write a suggested template (overwrites)"
    )
    args = parser.parse_args(argv)

    parsed_files = []
    for path in discovery.discover(args.inputs):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        parsed = (
            parsing.parse_python_text(text)
            if discovery.is_python(path)
            else parsing.parse_text(text)
        )
        parsed_files.append((discovery.relative_posix(path), parsed))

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
    fragments = _fragments(category_order, category_descs, parts, args.base_url)

    if args.template:
        with open(args.template, encoding="utf-8") as handle:
            template_text = handle.read()
        include_paths = template.relative_include_paths(
            [os.path.join(args.output_dir, path) for path, _c, _cat in fragments],
            args.template,
        )
        actual = template.parse_includes(template_text)
        missing = [p for p in include_paths if p not in actual]
        stale = [p for p in actual if p not in include_paths]
        duplicates = sorted({p for p in actual if actual.count(p) > 1})
        if missing or stale or duplicates:
            if missing:
                print("template is missing includes:", file=sys.stderr)
                for path in missing:
                    print("  %s" % path, file=sys.stderr)
                expected = list(zip(
                    [_cat for _path, _content, _cat in fragments], include_paths
                ))
                print(
                    template.diff_suggestion(template_text, expected, missing),
                    file=sys.stderr,
                )
            if stale:
                print("template has stale includes:", file=sys.stderr)
                for path in stale:
                    print("  %s" % path, file=sys.stderr)
            if duplicates:
                print("template has duplicate includes:", file=sys.stderr)
                for path in duplicates:
                    print("  %s" % path, file=sys.stderr)
            return 1

    for path, content, _cat in fragments:
        target = os.path.join(args.output_dir, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)

    if args.template_output:
        include_paths = template.relative_include_paths(
            [os.path.join(args.output_dir, path) for path, _c, _cat in fragments],
            args.template_output,
        )
        with open(args.template_output, "w", encoding="utf-8", newline="") as handle:
            handle.write(template.suggested_template(include_paths))
    return 0


if __name__ == "__main__":
    sys.exit(main())
