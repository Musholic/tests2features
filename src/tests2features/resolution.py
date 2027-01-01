"""Resolution: per-file topic nesting by comment indentation, aggregated
into top-level topics and parts.

Each parsed file is resolved independently: its annotation blocks — the
file header first, then test blocks in source order — build a topic tree
by comment-marker indentation. The file-header topic is the implicit
parent of every later topic at its own level and is never closed by a
same-level ``@topic``; among non-header topics, a ``@topic`` at level L
closes the previous topic at level L and opens a new one. A topic at a
shallower level nests under the last open topic at the next-shallower
level, and a repeated title reuses the existing topic: its stack entry
is truncated (along with everything opened after it) and the topic is re-pushed
under the last open shallower topic, so a repeated title at a deeper level never
re-parents under a still-open deeper sibling. A sibling truncated off the stack
keeps its old depth and is no longer open. ``@desc`` describes the most
recent topic, or, before any ``@topic``, the file's intro text; a repeated
``@desc`` on the same topic is an error even when the text is identical, an
intro conflicting with a depth-0 ``@desc`` on the same top-level topic is an
error, and an intro in a file that never opens a ``@topic`` is an error.
Descriptions are shared across files along the topic chain: the same
sub-topic title under the same chain of ancestors in two files is an error
naming both files and lines, even when the text is identical.
``@case`` attaches a bullet under the most recent topic.
"""

from dataclasses import dataclass, field

from .parsing import _sorted_tests, normalize


@dataclass
class BackingTest:
    path: str  # POSIX, relative to cwd
    line: int  # 1-based start line of the backing's annotation block


@dataclass
class Topic:
    title: str
    description: object = None
    cases: dict = field(default_factory=dict)  # case text -> [BackingTest]
    un_cased: list = field(default_factory=list)
    depth: int = 0  # nesting depth; 0 is top level
    parent: object = None  # enclosing Topic or None


@dataclass
class Part:
    """One source file's subtree under a top-level topic, in chain order."""

    topic: str  # the file's top-level topic this part belongs to
    path: str  # POSIX, relative to cwd
    topics: list = field(default_factory=list)  # [Topic], subtree in chain order


@dataclass
class FileResolution:
    topic_descs: dict = field(default_factory=dict)  # top-level topic -> header text
    topic_desc_lines: dict = field(default_factory=dict)  # top-level topic -> line of its header text
    parts: dict = field(default_factory=dict)  # top-level topic -> Part
    sub_descs: dict = field(default_factory=dict)  # sub-topic chain tuple -> (desc, line)


def _apply_block(ann, state):
    """Apply one annotation block to *state*; returns error messages.

    *state* is a dict with keys ``chain`` (list of Topic), ``by_title``
    (title -> Topic), ``stack`` (open ``(level, Topic)`` pairs; levels
    decrease, except the header topic's entry, which stays open at its
    own level), ``current`` (the most recently pushed or re-pushed
    Topic, or None), ``header_topic`` (the header's Topic or None), ``intro``
    (str or None), ``top_descs``
    (top-level topic -> header text), ``top_desc_lines``
    (top-level topic -> line of its header text), ``intro_line`` (line of
    the file intro, or None), ``sub_descs`` (sub-topic chain tuple ->
    (desc, line)), ``errors`` (list of (line, message)). The
    block's own line is used for its errors.
    """
    errors = []
    line = state["line"]
    level = state["level"]
    topic = None
    if ann.get("topic"):
        title = normalize(ann["topic"])
        topic = state["by_title"].get(title)
        # A topic at level L closes the previous non-header topic at
        # level L (and any deeper open topic), then re-attaches under
        # the last open topic at a shallower level. The header topic is
        # never closed by a same-level topic; it stays as the implicit
        # parent.
        header = state["header_topic"]
        state["stack"] = [e for e in state["stack"]
                          if e[0] < level or e[1] is header]
        # A repeated title truncates its own stack entry and everything
        # opened after it, before re-pushing, so re-parenting can never
        # cycle through a still-open deeper sibling.
        if topic is not None:
            for i, entry in enumerate(state["stack"]):
                if entry[1] is topic:
                    state["stack"] = state["stack"][:i]
                    break
        if topic is None:
            topic = Topic(title=title)
            state["by_title"][title] = topic
            state["chain"].append(topic)
        topic.depth = len(state["stack"])
        topic.parent = state["stack"][-1][1] if state["stack"] else None
        state["stack"].append((level, topic))
        state["current"] = topic
    if ann.get("desc"):
        desc = ann["desc"]
        if not state["chain"]:
            if state["intro"] is None:
                state["intro"] = desc
                state["intro_line"] = line
            else:
                errors.append((line, "conflicting file intro"))
        else:
            if topic is None:
                topic = state["current"]
            if topic.description is None:
                topic.description = desc
                if topic.depth:
                    chain_key = []
                    ancestor = topic
                    while ancestor is not None:
                        chain_key.append(ancestor.title)
                        ancestor = ancestor.parent
                    state["sub_descs"][tuple(reversed(chain_key))] = (desc, line)
            else:
                errors.append((line, 'conflicting @desc for topic "%s"' % topic.title))
            if topic.depth == 0:
                state["top_descs"].setdefault(topic.title, desc)
                state["top_desc_lines"].setdefault(topic.title, line)
    if ann.get("case"):
        if not state["chain"]:
            errors.append((line, "dangling @case without a resolved topic"))
        else:
            if topic is None:
                topic = state["current"]
            topic.cases.setdefault(normalize(ann["case"]), []).append(
                state["backing"]
            )
    return errors


def _descendants(root, chain):
    """*root* followed by every topic nested under it, in chain order."""
    return [t for t in chain if t is root or _under(t, root)]


def _under(topic, root):
    parent = topic.parent
    while parent is not None:
        if parent is root:
            return True
        parent = parent.parent
    return False


def resolve_file(rel_path, parsed):
    """Resolve one parsed file into per-top-level-topic parts.

    Returns ``(FileResolution, errors)``; *errors* is a list of
    ``(line, message)``. Independent of other files.
    """
    chain = []
    by_title = {}
    state = {"chain": chain, "by_title": by_title, "stack": [],
             "current": None, "header_topic": None, "intro": None,
             "intro_line": None, "top_descs": {}, "top_desc_lines": {},
             "sub_descs": {}, "errors": []}
    saw_test = False

    if parsed.header:
        state["line"] = parsed.header.line
        state["level"] = parsed.header.level
        state["errors"].extend(
            _apply_block(parsed.header.annotations, state)
        )
        if parsed.header.annotations.get("topic"):
            state["header_topic"] = state["by_title"].get(
                normalize(parsed.header.annotations["topic"])
            )
    for test in _sorted_tests(parsed):
        if not (test.annotations.get("topic") or test.annotations.get("desc")
                or test.annotations.get("case")):
            continue
        saw_test = True
        state["line"] = test.block_line
        state["level"] = test.level
        state["backing"] = BackingTest(path=rel_path, line=test.block_line)
        state["errors"].extend(_apply_block(test.annotations, state))

    if state["intro"] is not None and not chain:
        state["errors"].append(
            (state["intro_line"],
             "@desc before any @topic in a file with no @topic")
        )
    topic_descs = dict(state["top_descs"])
    topic_desc_lines = dict(state["top_desc_lines"])
    if chain and state["intro"] is not None:
        title = chain[0].title
        if title in topic_descs:
            state["errors"].append(
                (state["intro_line"],
                 'conflicting file intro and @desc for topic "%s"' % title)
            )
        else:
            topic_descs[title] = state["intro"]
            topic_desc_lines[title] = state["intro_line"]
    if not saw_test or not chain:
        return FileResolution(
            topic_descs=topic_descs, topic_desc_lines=topic_desc_lines, parts={}
        ), state["errors"]
    parts = {}
    for root in [t for t in chain if t.depth == 0]:
        parts[root.title] = Part(
            topic=root.title, path=rel_path, topics=_descendants(root, chain)
        )
    for topic in chain:
        for backings in topic.cases.values():
            backings.sort(key=lambda b: b.line)
        topic.un_cased.sort(key=lambda b: b.line)
    return FileResolution(
        topic_descs=topic_descs, topic_desc_lines=topic_desc_lines, parts=parts,
        sub_descs=state["sub_descs"]
    ), state["errors"]


def resolve_files(parsed_files):
    """*parsed_files*: iterable of ``(rel_posix_path, ParsedFile)``.

    Returns ``(topic_order, topic_descs, parts, errors)``: top-level
    topics in first-seen sorted-discovery order, their shared header
    texts, the parts (grouped by top-level topic, files in discovery
    order), and error messages. A top-level topic's header text is
    shared across files: a second definition is an error naming both
    files and lines, even when the text is identical. So is a sub-topic's
    description along its chain of ancestor titles.
    """
    topic_order = []
    topic_descs = {}
    parts = []
    errors = []
    seen_parts = set()
    desc_first = {}  # top-level topic -> (path, line)
    for rel_path, parsed in sorted(parsed_files, key=lambda item: item[0]):
        resolution, file_errors = resolve_file(rel_path, parsed)
        errors.extend(
            "%s:%d: %s" % (rel_path, ln, msg) for ln, msg in file_errors
        )
        for topic, description in resolution.topic_descs.items():
            line = resolution.topic_desc_lines.get(topic, 0)
            if topic in desc_first:
                first_path, first_line = desc_first[topic]
                errors.append(
                    (
                        '%s:%d vs %s:%d: conflicting @desc for topic "%s"'
                        % (first_path, first_line, rel_path, line, topic)
                    )
                )
            else:
                desc_first[topic] = (rel_path, line)
            topic_descs.setdefault(topic, description)
        for chain_key, (description, line) in resolution.sub_descs.items():
            if chain_key in desc_first:
                first_path, first_line = desc_first[chain_key]
                errors.append(
                    (
                        '%s:%d vs %s:%d: conflicting @desc for topic "%s"'
                        % (first_path, first_line, rel_path, line, chain_key[-1])
                    )
                )
            else:
                desc_first[chain_key] = (rel_path, line)
        for topic, part in resolution.parts.items():
            if topic not in topic_order:
                topic_order.append(topic)
            key = (topic, rel_path)
            if key in seen_parts:
                continue
            seen_parts.add(key)
            parts.append(part)
    return topic_order, topic_descs, parts, errors