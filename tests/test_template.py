# @topic Output & Templates
# @desc The committed template holds only the document header and the
#   include list in reader order; the generator slugifies topic titles
#   into directory names and inserts missing includes at category
#   anchors, preserving your ordering.
"""Unit seam: template slugification and diff insertion positions."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.template import _insertion_lines, slugify

TEMPLATE = """= T

include::cat-a/header.adoc[]
include::cat-a/part1.adoc[]
include::cat-b/header.adoc[]
"""
EXPECTED = [
    ("cat-a", "cat-a/header.adoc"),
    ("cat-a", "cat-a/part1.adoc"),
    ("cat-a", "cat-a/part2.adoc"),
    ("cat-b", "cat-b/header.adoc"),
    ("cat-b", "cat-b/part2.adoc"),
    ("cat-c", "cat-c/header.adoc"),
]


class TestSlugify(unittest.TestCase):
    # @topic Slugifying topic titles
    # @case Topic titles slugify to directory names: lowercase, hyphens for spaces, punctuation dropped
    def test_slugify(self):
        self.assertEqual(slugify("FUSE filesystem"), "fuse-filesystem")
        self.assertEqual(
            slugify("Server lifecycle and configuration"),
            "server-lifecycle-and-configuration",
        )
        self.assertEqual(slugify("A__B!!  C"), "a-b-c")


class TestInsertionLines(unittest.TestCase):
    # @topic Inserting missing includes
    # @case A missing include of an existing category lands after that category's last include
    def test_same_category_anchor_is_after_last_include_of_category(self):
        missing = ["cat-a/part2.adoc"]
        self.assertEqual(
            _insertion_lines(TEMPLATE.splitlines(), EXPECTED, missing), [4]
        )

    # @case A brand-new category falls back to after the last include overall
    def test_new_category_falls_back_after_last_include_overall(self):
        missing = ["cat-c/header.adoc"]
        self.assertEqual(
            _insertion_lines(TEMPLATE.splitlines(), EXPECTED, missing), [5]
        )

    # @case A template with no includes falls back to the end of the document
    def test_no_includes_falls_back_to_end_of_document(self):
        lines = ["= T", ""]
        missing = ["cat-a/header.adoc"]
        self.assertEqual(_insertion_lines(lines, EXPECTED, missing), [2])


if __name__ == "__main__":
    unittest.main()
