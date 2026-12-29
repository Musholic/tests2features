"""Resolution: per-file topic chains, aggregated into top-level topics and parts.

Each parsed file is resolved independently: its annotation blocks — the
file header first, then test blocks in source order — build a linear
chain of topics. The first ``@topic`` is top level; each later ``@topic``
whose title is new becomes a sub-topic of the immediately preceding
topic in that file, and a repeated title reuses the existing topic.
``@desc`` describes the most recent topic, or, before any ``@topic``,
the file's intro text. ``@case`` attaches a bullet under the most
recent topic.
"""

from dataclasses import dataclass, field

from .parsing import _sorted_tests, normalize


@dataclass
class BackingTest:
    path: str  # POSIX, relative to cwd
    name: str
    fn_line: int


@dataclass
class Topic:
    title: str
    description: object = None
    cases: dict = field(default_factory=dict)  # case text -> [BackingTest]
    un_cased: list = field(default_factory=list)


@dataclass
class Part:
    """One source file's topic chain, in chain order."""

    topic: str  # the file's top-level topic
    path: str  # POSIX, relative to cwd
    topics: list = field(default_factory=list)  # [Topic], chain order


@dataclass
class FileResolution:
    topic_descs: dict = field(default_factory=dict)  # top-level topic -> header text
    parts: dict = field(default_factory=dict)  # top-level topic -> Part


def _apply_block(ann, state):
    """Apply one annotation block to *state*; returns error messages.

    *state* is a dict with keys ``chain`` (list of Topic), ``by_title``
    (title -> Topic), ``intro`` (str or None), ``top_descs`` (top-level
    topic -> header text), ``errors`` (list of (line, message)). The
    block's own line is used for its errors.
    """
    errors = []
    line = state["line"]
    topic = None
    if ann.get("topic"):
        title = normalize(ann["topic"])
        topic = state["by_title"].get(title)
        if topic is None:
            topic = Topic(title=title)
            state["by_title"][title] = topic
            state["chain"].append(topic)
    if ann.get("desc"):
        desc = normalize(ann["desc"])
        if not state["chain"]:
            if state["intro"] is None:
                state["intro"] = desc
            elif state["intro"] != desc:
                errors.append((line, "conflicting file intro"))
        else:
            if topic is None:
                topic = state["chain"][-1]
            if topic.description is None:
                topic.description = desc
            elif topic.description != desc:
                errors.append((line, 'conflicting @desc for topic "%s"' % topic.title))
            if topic is state["chain"][0]:
                state["top_descs"].setdefault(topic.title, desc)
    if ann.get("case"):
        if not state["chain"]:
            errors.append((line, "dangling @case without a resolved topic"))
        else:
            if topic is None:
                topic = state["chain"][-1]
            topic.cases.setdefault(normalize(ann["case"]), []).append(
                state["backing"]
            )
    return errors


def resolve_file(rel_path, parsed):
    """Resolve one parsed file into its topic chain and part. Independent of other files."""
    chain = []
    by_title = {}
    state = {"chain": chain, "by_title": by_title, "intro": None,
             "top_descs": {}, "errors": []}
    part = None
    seen_test_names = set()

    if parsed.header:
        state["line"] = parsed.header.line
        state["errors"].extend(
            _apply_block(parsed.header.annotations, state)
        )
    for test in _sorted_tests(parsed):
        if test.name in seen_test_names:
            continue  # duplicate backing tests deduplicate within the file
        seen_test_names.add(test.name)
        if not (test.annotations.get("topic") or test.annotations.get("desc")
                or test.annotations.get("case")):
            continue
        if part is None and chain:
            part = Part(topic=chain[0].title, path=rel_path, topics=chain)
        state["line"] = test.block_line
        state["backing"] = BackingTest(
            path=rel_path, name=test.name, fn_line=test.fn_line
        )
        state["errors"].extend(_apply_block(test.annotations, state))

    topic_descs = dict(state["top_descs"])
    if chain and state["intro"] is not None:
        topic_descs.setdefault(chain[0].title, state["intro"])
    if part is None:
        return FileResolution(topic_descs=topic_descs, parts={})
    for topic in chain:
        for backings in topic.cases.values():
            backings.sort(key=lambda b: b.fn_line)
        topic.un_cased.sort(key=lambda b: b.fn_line)
    return FileResolution(
        topic_descs=topic_descs, parts={chain[0].title: part}
    )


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