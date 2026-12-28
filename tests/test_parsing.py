# @category Parsing
# @category_desc Parsing turns annotated source into ParsedFile structures.
# @feature Annotation parsing
# @description Annotation blocks attach to the test directly below them,
#   inherit file-header defaults, and report misplaced or unparseable
#   constructs as language-neutral errors.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import parse_block, parse_text, parse_python_text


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

    # @case Prose without a tag is ignored and the last tag wins
    def test_prose_without_tag_ignored_and_last_tag_wins(self):
        block = parse_block(
            ["/// stray prose", "/// @feature First", "/// @feature Second"],
            "///",
        )
        self.assertEqual(block, {"feature": "Second"})

    # @case A block attaches only when directly above a test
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
            [(1, "annotation block is not directly above a test")],
        )

    # @case Rust fn variants and attribute lines are skipped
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

    # @case A test without a parseable definition errors at the test line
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
            [(2, "test without a parseable definition")],
        )

    # @case A header after the first test is ignored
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

    # @case A prose-only run above a non-test is not an orphan
    def test_prose_only_run_above_non_test_is_not_orphan(self):
        parsed = parse_text(
            "/// just prose\n"
            "fn helper() {}\n"
            "/// @case A\n"
            "fn also_helper() {}\n"
        )
        self.assertEqual(
            [(e.line, e.message) for e in parsed.errors],
            [(3, "annotation block is not directly above a test")],
        )


class TestPythonParsing(unittest.TestCase):
    # @case A leading header run and module-level Python tests
    def test_python_header_and_module_level_test(self):
        parsed = parse_python_text(
            "# @category Parsing\n"
            "# @category_desc Annotation parsing for the catalog generator.\n"
            "\n"
            "import os\n"
            "\n"
            "# @case Module-level pytest function\n"
            "def test_module_level():\n"
            "    pass\n"
        )
        header = parsed.header
        self.assertEqual(header["category"], "Parsing")
        self.assertEqual(header["category_desc"], "Annotation parsing for the catalog generator.")
        self.assertEqual(header.line, 1)
        tests = parsed.tests
        self.assertEqual([t.name for t in tests], ["test_module_level"])
        self.assertEqual(tests[0].annotations, {"case": "Module-level pytest function"})
        self.assertEqual(tests[0].fn_line, 7)
        self.assertEqual(tests[0].block_line, 6)
        self.assertEqual(parsed.errors, [])

    # @case Python blocks above indented class methods attach
    def test_python_block_above_indented_test_in_class(self):
        parsed = parse_python_text(
            "def test_a():\n"
            "    pass\n"
            "import unittest\n"
            "\n"
            "class TestSuite(unittest.TestCase):\n"
            "    # @feature Class-based suite\n"
            "    def test_method(self):\n"
            "        pass\n"
        )
        tests = parsed.tests
        self.assertEqual([t.name for t in tests], ["test_method"])
        self.assertEqual(tests[0].annotations, {"feature": "Class-based suite"})
        self.assertEqual(tests[0].fn_line, 7)
        self.assertEqual(tests[0].block_line, 6)
        self.assertEqual(parsed.errors, [])

    # @case Decorator and blank lines between block and def are skipped
    def test_python_decorator_and_blank_lines_skipped(self):
        parsed = parse_python_text(
            "def test_a():\n"
            "    pass\n"
            "import pytest\n"
            "# @case Decorated\n"
            "@pytest.mark.slow\n"
            "\n"
            "def test_decorated():\n"
            "    pass\n"
        )
        tests = parsed.tests
        self.assertEqual([t.name for t in tests], ["test_decorated"])
        self.assertEqual(tests[0].fn_line, 7)
        self.assertEqual(tests[0].block_line, 4)
        self.assertEqual(parsed.errors, [])

    def test_python_continuation_lines(self):
        parsed = parse_python_text(
            "# @category Cat\n"
            "#   extra words\n"
            "\n"
            "import os\n"
            "# @case One\n"
            "#   two\n"
            "def test_t():\n"
            "    pass\n"
        )
        self.assertEqual(parsed.header["category"], "Cat extra words")
        self.assertEqual(parsed.tests[0].annotations, {"case": "One two"})

    # @case A header run after imports, separated from tests, acts as the file header
    def test_python_header_after_imports(self):
        parsed = parse_python_text(
            "# @category Parsing\n"
            "# @feature F\n"
            "\n"
            "import os\n"
            "\n"
            "def test_x():\n"
            "    pass\n"
        )
        self.assertEqual(parsed.header["category"], "Parsing")
        self.assertEqual(parsed.tests, [])
        self.assertEqual(parsed.errors, [])

    # @case A Python block not above a test errors neutrally
    def test_python_block_not_directly_above_test_errors(self):
        parsed = parse_python_text(
            "# @case A\n"
            "def test_a():\n"
            "    pass\n"
            "# @case Detached\n"
            "\n"
            "def helper():\n"
            "    pass\n"
        )
        self.assertEqual([t.name for t in parsed.tests], ["test_a"])
        self.assertEqual(
            [(e.line, e.message) for e in parsed.errors],
            [(4, "annotation block is not directly above a test")],
        )

    # @case A Python def without a parseable signature errors
    def test_python_test_without_parseable_definition_errors(self):
        parsed = parse_python_text(
            "# @case A\n"
            "def test_a():\n"
            "    pass\n"
            "# @case B\n"
            "def test_no_paren\n"
        )
        self.assertEqual([t.name for t in parsed.tests], ["test_a"])
        self.assertEqual(
            [(e.line, e.message) for e in parsed.errors],
            [(5, "test without a parseable definition")],
        )
