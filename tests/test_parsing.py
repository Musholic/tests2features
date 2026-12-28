import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import parse_block, parse_text


class TestParsing(unittest.TestCase):
    def test_continuation_and_generic_tags(self):
        parsed = parse_text(
            "//! @category  Cat\n"
            "//!   extra words\n"
            "//! @category_desc Desc\n"
            "//! @case One\n"
            "//!   two\n"
        )
        header = parsed.header
        self.assertEqual(header["category"], "Cat extra words")
        self.assertEqual(header["category_desc"], "Desc")
        self.assertEqual(header["case"], "One two")
        self.assertEqual(header.line, 1)
        self.assertEqual(parsed.errors, [])

    def test_prose_without_tag_ignored_and_last_tag_wins(self):
        block = parse_block(
            ["/// stray prose", "/// @feature First", "/// @feature Second"],
            "///",
        )
        self.assertEqual(block, {"feature": "Second"})

    def test_block_only_attaches_immediately_above_test(self):
        parsed = parse_text(
            "/// @case Detached\n"
            "\n"
            "#[test]\n"
            "fn detached() {}\n"
            "/// @case Attached\n"
            "#[test]\n"
            "fn attached() {}\n"
        )
        tests = parsed.tests
        self.assertEqual([t.name for t in tests], ["attached"])
        self.assertEqual(tests[0].annotations, {"case": "Attached"})
        self.assertEqual(tests[0].fn_line, 7)
        self.assertEqual(tests[0].block_line, 5)
        self.assertEqual(
            [(e.line, e.message) for e in parsed.errors],
            [(1, "annotation block is not directly above a #[test]")],
        )

    def test_fn_variants_and_skipped_lines(self):
        parsed = parse_text(
            "/// @case A\n"
            "#[test]\n"
            "#[allow(dead_code)]\n"
            "pub async fn async_pub() {}\n"
            "mod tests {\n"
            "/// @case B\n"
            "#[test]\n"
            "async fn async_only() {}\n"
            "}\n"
            "impl Foo {\n"
            "/// @case C\n"
            "#[test]\n"
            "pub fn pub_only() {}\n"
            "}\n"
        )
        self.assertEqual(
            [(t.name, t.fn_line, t.block_line) for t in parsed.tests],
            [("async_pub", 4, 1), ("async_only", 8, 6), ("pub_only", 13, 11)],
        )
        self.assertEqual(parsed.errors, [])

    def test_test_without_parseable_fn_errors_at_test_line_and_adds_no_test(self):
        parsed = parse_text(
            "/// @case A\n"
            "#[test]\n"
            "struct NotFn;\n"
            "#[test]\n"
            "fn ok() {}\n"
        )
        self.assertEqual(parsed.tests, [])
        self.assertEqual(
            [(e.line, e.message) for e in parsed.errors],
            [(2, "#[test] without a parseable fn")],
        )

    def test_header_after_first_test_is_ignored(self):
        # Spec: multiple //! headers are "not required in v1 — their handling
        # is unspecified, not forbidden"; this pins the current behaviour.
        parsed = parse_text(
            "/// @case A\n"
            "#[test]\nfn first() {}\n"
            "//! @category Late\n//! @feature Late feature\n"
            "/// @case B\n"
            "#[test]\nfn second() {}\n"
        )
        self.assertIsNone(parsed.header)
        self.assertEqual([t.name for t in parsed.tests], ["first", "second"])
        self.assertEqual(parsed.errors, [])

    def test_prose_only_run_above_non_test_is_not_orphan(self):
        parsed = parse_text(
            "/// just prose\n"
            "fn helper() {}\n"
            "/// @case A\n"
            "fn also_helper() {}\n"
        )
        self.assertEqual(
            [(e.line, e.message) for e in parsed.errors],
            [(3, "annotation block is not directly above a #[test]")],
        )
