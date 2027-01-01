# @topic Resolving topic trees
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import AnnotationBlock, ParsedFile, ParsedTest
from tests2features.resolution import resolve_file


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
        result = resolve_file("f.rs", parsed)

        self.assertEqual(list(result.parts), ["H"])
        titles = [t.title for t in result.parts["H"].topics]
        self.assertEqual(titles, ["H", "A", "B"])
        by_title = {t.title: t for t in result.parts["H"].topics}
        self.assertIs(by_title["A"].parent, by_title["H"])
        self.assertIs(by_title["B"].parent, by_title["A"])
        self.assertEqual(sorted(by_title["A"].cases), ["1", "3"])
        self.assertEqual(sorted(by_title["B"].cases), ["2"])


if __name__ == "__main__":
    unittest.main()
