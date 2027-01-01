# @topic Resolving topic trees
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import AnnotationBlock, ParsedFile, ParsedTest
from tests2features.resolution import resolve_file, resolve_files


class TestResolution(unittest.TestCase):
    # @case A repeated topic title at a deeper level reuses the topic and re-parents it under the last enclosing topic
    def test_repeated_title_at_deeper_level_terminates_and_reparents(self):
        # A repeated title reappears at a deeper level while a deeper
        # sibling (B) is open: it must reuse topic A, truncate A's stack
        # entry and everything opened after it, and re-push A under the
        # last open shallower topic (the header H) — no parent cycle.
        parsed = ParsedFile(
            header=AnnotationBlock(annotations={"topic": "H"}, line=1, level=0),
            tests=[
                ParsedTest(annotations={"topic": "A", "case": "1"},
                           block_line=3, level=0),
                ParsedTest(annotations={"topic": "B", "case": "2"},
                           block_line=5, level=4),
                ParsedTest(annotations={"topic": "A", "case": "3"},
                           block_line=7, level=8),
            ],
        )
        result, errors = resolve_file("f.rs", parsed)
        self.assertEqual(errors, [])

        self.assertEqual(list(result.parts), ["H"])
        titles = [t.title for t in result.parts["H"].topics]
        self.assertEqual(titles, ["H", "A", "B"])
        by_title = {t.title: t for t in result.parts["H"].topics}
        self.assertIs(by_title["A"].parent, by_title["H"])
        self.assertIs(by_title["B"].parent, by_title["A"])
        self.assertEqual(sorted(by_title["A"].cases), ["1", "3"])
        self.assertEqual(sorted(by_title["B"].cases), ["2"])

    # @case A file intro in a file that never opens a @topic is an error
    def test_intro_without_topic_is_error(self):
        parsed = ParsedFile(
            header=AnnotationBlock(annotations={"desc": "Intro"}, line=1, level=0),
            tests=[],
        )
        _result, errors = resolve_file("f.rs", parsed)
        self.assertEqual(
            errors, [(1, "@desc before any @topic in a file with no @topic")]
        )

    # @case A file intro conflicting with a depth-0 @desc on the same top-level topic is an error
    def test_intro_conflicting_with_topic_desc_is_error(self):
        parsed = ParsedFile(
            header=AnnotationBlock(annotations={"desc": "Intro"}, line=1, level=0),
            tests=[ParsedTest(
                annotations={"topic": "T", "desc": "Topic desc"},
                block_line=3, level=0,
            )],
        )
        _result, errors = resolve_file("f.rs", parsed)
        self.assertEqual(
            errors,
            [(1, 'conflicting file intro and @desc for topic "T"')],
        )

    # @case A repeated cross-file top-level @desc is an error even when the text is identical
    def test_cross_file_top_level_desc_repeat_is_error_even_when_identical(self):
        def _file(desc):
            return ParsedFile(
                header=None,
                tests=[ParsedTest(
                    annotations={"topic": "Shared", "desc": desc},
                    block_line=1, level=0,
                )],
            )

        _order, _descs, _parts, errors = resolve_files([
            ("a.rs", _file("Same")),
            ("b.rs", _file("Same")),
        ])
        self.assertEqual(
            errors,
            ['a.rs:1 vs b.rs:1: conflicting @desc for topic "Shared"'],
        )

    # @case A cross-file sub-topic @desc under the same top-level chain is an error even when the text is identical
    def test_cross_file_subtopic_desc_repeat_is_error_even_when_identical(self):
        def _file():
            return ParsedFile(
                header=None,
                tests=[
                    ParsedTest(annotations={"topic": "A"}, block_line=1, level=0),
                    ParsedTest(annotations={"topic": "B", "desc": "Same"},
                               block_line=3, level=1),
                ],
            )

        _order, _descs, _parts, errors = resolve_files([
            ("a.rs", _file()),
            ("b.rs", _file()),
        ])
        self.assertEqual(
            errors,
            ['a.rs:3 vs b.rs:3: conflicting @desc for topic "B"'],
        )

    # @case The same sub-topic title under a different top-level chain does not conflict
    def test_subtopic_desc_under_different_chains_does_not_conflict(self):
        def _file(top):
            return ParsedFile(
                header=None,
                tests=[
                    ParsedTest(annotations={"topic": top}, block_line=1, level=0),
                    ParsedTest(annotations={"topic": "B", "desc": "Same"},
                               block_line=3, level=1),
                ],
            )

        _order, _descs, _parts, errors = resolve_files([
            ("a.rs", _file("A")),
            ("b.rs", _file("C")),
        ])
        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
