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
recent topic, or, before any ``@topic``, the file's intro text.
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
    parts: dict = field(default_factory=dict)  # top-level topic -> Part


def _apply_block(ann, state):
    """Apply one annotation block to *state*; returns error messages.

    *state* is a dict with keys ``chain`` (list of Topic), ``by_title``
    (title -> Topic), ``stack`` (open ``(level, Topic)`` pairs; levels
    decrease, except the header topic's entry, which stays open at its
    own level), ``current`` (the most recently pushed or re-pushed
    Topic, or None), ``header_topic`` (the header's Topic or None), ``intro``
    (str or None), ``top_descs``
    (top-level topic -> header text), ``errors`` (list of (line,
    message)). The block's own line is used for its errors.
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
            elif state["intro"] != desc:
                errors.append((line, "conflicting file intro"))
        else:
            if topic is None:
                topic = state["current"]
            if topic.description is None:
                topic.description = desc
            elif topic.description != desc:
                errors.append((line, 'conflicting @desc for topic "%s"' % topic.title))
            if topic.depth == 0:
                state["top_descs"].setdefault(topic.title, desc)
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
    """Resolve one parsed file into per-top-level-topic parts. Independent of other files."""
    chain = []
    by_title = {}
    state = {"chain": chain, "by_title": by_title, "stack": [],
             "current": None, "header_topic": None, "intro": None,
             "top_descs": {}, "errors": []}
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

    topic_descs = dict(state["top_descs"])
    if chain and state["intro"] is not None:
        topic_descs.setdefault(chain[0].title, state["intro"])
    if not saw_test or not chain:
        return FileResolution(topic_descs=topic_descs, parts={})
    parts = {}
    for root in [t for t in chain if t.depth == 0]:
        parts[root.title] = Part(
            topic=root.title, path=rel_path, topics=_descendants(root, chain)
        )
    for topic in chain:
        for backings in topic.cases.values():
            backings.sort(key=lambda b: b.line)
        topic.un_cased.sort(key=lambda b: b.line)
    return FileResolution(topic_descs=topic_descs, parts=parts)


def resolve_files(parsed_files):
    """*parsed_files*: iterable of ``(rel_posix_path, ParsedFile)``.

    Returns ``(topic_order, topic_descs, parts)``: top-level topics in
    first-seen sorted-discovery order, their shared header texts, and the
    parts (grouped by top-level topic, files in discovery order).
    """
    topic_order = []
    topic_descs = {}
    parts = []
    seen_parts = set()
    for rel_path, parsed in sorted(parsed_files, key=lambda item: item[0]):
        resolution = resolve_file(rel_path, parsed)
        for topic, description in resolution.topic_descs.items():
            topic_descs.setdefault(topic, description)
        for topic, part in resolution.parts.items():
            if topic not in topic_order:
                topic_order.append(topic)
            key = (topic, rel_path)
            if key in seen_parts:
                continue
            seen_parts.add(key)
            parts.append(part)
    return topic_order, topic_descs, parts