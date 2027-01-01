"""CLI entry point: positional inputs, ``--output-dir``, template flags, ``--base-url``."""

import argparse
import os
import shutil
import subprocess
import sys

from . import (
    appendix,
    discovery,
    parsing,
    rendering,
    resolution,
    template,
    validation,
)


def _appendix_fragment(parts, parsed_files, sources, base_url):
    """Appendix fragment content, or None when no file has backing tests.

    One entry per source file with backing tests: the file's GitHub link,
    then one anchored listing per backing test over its detected-test range.
    """
    parsed_by_path = {rel: parsed for rel, parsed in parsed_files}
    backings_by_file = {}
    for part in parts:
        backings = backings_by_file.setdefault(part.path, [])
        for topic in part.topics:
            for group in list(topic.cases.values()) + [topic.un_cased]:
                backings.extend(group)
    files = []
    for path in sorted(backings_by_file):
        lines = sources[path].splitlines()
        ranges = {
            test.block_line: (start, end)
            for test, start, end in appendix.test_ranges(lines, parsed_by_path[path])
        }
        listings = []
        for backing in sorted(backings_by_file[path], key=lambda b: b.line):
            start, end = ranges[backing.line]
            language = parsing.parser_for(path).LANGUAGE
            listings.append((
                appendix.anchor_for(path, backing.line),
                language,
                appendix.trim_listing(lines[start - 1:end]),
            ))
        files.append((path, listings))
    if not files:
        return None
    return appendix.render_appendix(files, base_url)


def _revision():
    """``git describe --tags --always`` output, or None when git cannot describe.

    Stable per commit, so regenerating at the same commit reproduces the
    stamp byte-for-byte.
    """
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


class _MergedTopic:
    """One topic's content merged across every file annotating it."""

    def __init__(self, title, depth):
        self.title = title
        self.depth = depth
        self.description = None
        self.cases = {}
        self.un_cased = []
        self.children = []


def _title_chain(topic):
    """(title, ...) from the top-level topic down to *topic*."""
    chain = []
    while topic is not None:
        chain.append(topic.title)
        topic = topic.parent
    return tuple(reversed(chain))


def _merge_topic(topic, description, topic_parts):
    """Merge one top-level topic's parts into a topic tree.

    A topic shared by several files lands in one node: the first file's
    description wins, cases and uncased backings concatenate in file
    discovery order.
    """
    root = _MergedTopic(topic, 0)
    root.description = description
    by_chain = {(topic,): root}
    for part in topic_parts:
        for part_topic in part.topics:
            chain = _title_chain(part_topic)
            node = by_chain.get(chain)
            if node is None:
                node = _MergedTopic(part_topic.title, part_topic.depth)
                by_chain[chain] = node
                by_chain[_title_chain(part_topic.parent)].children.append(node)
            if node.description is None:
                node.description = part_topic.description
            for case, backings in part_topic.cases.items():
                node.cases.setdefault(case, []).extend(backings)
            node.un_cased.extend(part_topic.un_cased)
    return root


def _emit_topic_fragments(node, slugs, fragments, base_url, embed, no_source_links):
    """Append *node* and its children, parent before children, in reader order."""
    path = "generated/%s.adoc" % "/".join(template.slugify(s) for s in slugs)
    fragments.append((
        path,
        rendering.render_topic(
            node.title, node.depth, node.description, node.cases, node.un_cased,
            base_url=base_url, embed=embed, no_source_links=no_source_links,
        ),
        slugs[0],
    ))
    for child in node.children:
        _emit_topic_fragments(
            child, slugs + (child.title,), fragments, base_url, embed, no_source_links
        )


def _fragments(topic_order, topic_descs, parts, base_url, embed=False,
               no_source_links=False):
    """(output-relative fragment path, content, top-level topic) per topic.

    One fragment per topic at every level, path = the topic's slug chain
    joined with "/"; ordered by top-level topic (first-seen discovery
    order), parent before its children, children in first-seen order.
    """
    fragments = []
    for topic in topic_order:
        topic_parts = [part for part in parts if part.topic == topic]
        if not topic_parts:
            continue
        root = _merge_topic(topic, topic_descs.get(topic), topic_parts)
        _emit_topic_fragments(root, (topic,), fragments, base_url, embed,
                              no_source_links)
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
    parser.add_argument(
        "--standalone",
        nargs="?",
        const="README.adoc",
        default=None,
        metavar="PATH",
        help="also flatten template and fragments into one self-contained file",
    )
    parser.add_argument(
        "--no-source-links",
        action="store_true",
        help="emit prose and bullets with no footnotes, anchor links, or appendix",
    )
    parser.add_argument(
        "--no-revision",
        action="store_true",
        help="write an empty revision fragment instead of the git describe stamp",
    )
    args = parser.parse_args(argv)
    if args.no_source_links and args.embed_source:
        print(
            "--no-source-links cannot be combined with --embed-source",
            file=sys.stderr,
        )
        return 1
    if args.base_url:
        args.base_url = args.base_url.rstrip("/")

    parsed_files = []
    sources = {}
    for path in discovery.discover(args.inputs):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        parser = parsing.parser_for(path)
        parsed = parser.parse(text)
        rel_path = discovery.relative_posix(path)
        parsed_files.append((rel_path, parsed))
        sources[rel_path] = text

    errors = validation.validate_files(parsed_files)
    if errors:
        for path, line, message in sorted(errors, key=lambda e: (e[0], e[1])):
            print("%s:%s: %s" % (path, line, message), file=sys.stderr)
        return 1

    topic_order, topic_descs, parts, resolution_errors = resolution.resolve_files(
        parsed_files
    )
    if resolution_errors:
        for message in resolution_errors:
            print(message, file=sys.stderr)
        return 1
    fragments = _fragments(
        topic_order, topic_descs, parts, args.base_url,
        embed=args.embed_source, no_source_links=args.no_source_links,
    )
    if args.embed_source:
        appendix_content = _appendix_fragment(parts, parsed_files, sources, args.base_url)
        if appendix_content is not None:
            fragments.append(("generated/test-sources.adoc", appendix_content, None))
    if args.no_revision:
        fragments.append(("revision.adoc", "", None))
    else:
        revision = _revision()
        if revision is not None:
            fragments.append(("revision.adoc", "Revision: %s\n" % revision, None))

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

    if args.standalone:
        contents_by_include = {
            include: content
            for (_path, content, _cat), include in zip(fragments, include_paths)
        }
        flattened = template.flatten(template_text, contents_by_include)
        os.makedirs(os.path.dirname(args.standalone) or ".", exist_ok=True)
        with open(args.standalone, "w", encoding="utf-8", newline="") as handle:
            handle.write(flattened)
    return 0


if __name__ == "__main__":
    sys.exit(main())
