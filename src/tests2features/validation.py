"""Unconditional validation over parsed files.

Validation iterates parsed files in sorted path order: the file header
first, then tests within a file in block-line order. The annotation
vocabulary is exactly ``@topic``, ``@desc``, and ``@case``; any other
tag fails at its block's line. A test whose block and file have no
``@topic`` in scope dangles its ``@case`` at the test's line. A topic's
``@desc`` is defined at most once: a later occurrence is a conflict at
that later block's line, even when the text is identical. A
top-level topic's header text is shared across files: a second
definition is a conflict naming both files and lines. A file's
intro text (``@desc`` before any ``@topic``) belongs to the
file's first top-level topic and conflicts across files the same way;
a second intro in the same file, an intro conflicting with a depth-0
``@desc`` on that topic, or an intro in a file that never opens a
``@topic`` is an error.
"""

from .parsing import _sorted_tests, normalize
from .resolution import Topic

KNOWN_TAGS = ("topic", "desc", "case")


def validate_files(parsed_files):
    """*parsed_files*: iterable of ``(rel_posix_path, ParsedFile)``.

    Return ``[(path, line, message)]`` sorted by path then line.
    Parse-level errors are reported separately by the parser.
    """
    errors = []
    ordered = sorted(parsed_files, key=lambda item: item[0])
    # Top-level topic -> first-seen intro text, across files.
    intro_first = {}
    # Top-level topic -> (path, line) of its first header text, across files.
    desc_first = {}

    for rel_path, parsed in ordered:
        chain = []
        by_title = {}
        intro = [None]
        intro_line = [0]

        def _topic_for(ann):
            if not ann.get("topic"):
                return chain[-1] if chain else None
            title = normalize(ann["topic"])
            topic = by_title.get(title)
            if topic is None:
                topic = Topic(title=title)
                by_title[title] = topic
                chain.append(topic)
                if len(chain) == 1 and intro[0] is not None:
                    if title in intro_first:
                        errors.append(
                            (rel_path, header_line, "conflicting file intro")
                        )
                    else:
                        intro_first[title] = intro[0]
            return topic

        def _check_desc(ann, line):
            if not ann.get("desc"):
                return
            desc = ann["desc"]
            if not chain:
                if intro[0] is None:
                    intro[0] = desc
                    intro_line[0] = line
                else:
                    errors.append((rel_path, line, "conflicting file intro"))
                return
            topic = chain[-1]
            if topic.description is None:
                topic.description = desc
                if intro[0] is not None and topic is chain[0]:
                    errors.append(
                        (rel_path, intro_line[0],
                         'conflicting file intro and @desc for topic "%s"'
                         % topic.title)
                    )
            else:
                errors.append(
                    (rel_path, line, 'conflicting @desc for topic "%s"' % topic.title)
                )
            if len(chain) == 1:
                # Top-level topic: its header text is shared across files.
                # Same-file repeats are already reported by the
                # topic.description check above.
                if topic.title in desc_first:
                    first_path, first_line = desc_first[topic.title]
                    if first_path != rel_path:
                        errors.append(
                            (rel_path, line,
                             '%s:%d vs %s:%d: conflicting @desc for topic "%s"'
                             % (first_path, first_line, rel_path, line, topic.title))
                        )
                else:
                    desc_first[topic.title] = (rel_path, line)

        header_line = parsed.header.line if parsed.header else 0
        if parsed.header:
            header_ann = parsed.header.annotations
            for tag in header_ann:
                if tag not in KNOWN_TAGS:
                    errors.append((rel_path, header_line, "unknown @tag @%s" % tag))
            _topic_for(header_ann)
            _check_desc(header_ann, header_line)
            if header_ann.get("case") and not chain:
                errors.append(
                    (rel_path, header_line,
                     "dangling @case without a resolved topic")
                )

        for test in _sorted_tests(parsed):
            ann = test.annotations
            for tag in ann:
                if tag not in KNOWN_TAGS:
                    errors.append(
                        (rel_path, test.block_line, "unknown @tag @%s" % tag)
                    )
            _topic_for(ann)
            _check_desc(ann, test.block_line)
            if ann.get("case") and not chain:
                errors.append(
                    (rel_path, test.block_line,
                     "dangling @case without a resolved topic")
                )

        if intro[0] is not None and not chain:
            errors.append(
                (rel_path, intro_line[0],
                 "@desc before any @topic in a file with no @topic")
            )

    return sorted(errors, key=lambda e: (e[0], e[1]))