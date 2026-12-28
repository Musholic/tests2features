# @category Annotating tests
# @category_desc Documentation lives next to the tests that prove it. Write a
#   short annotation block above a test — in Rust or Python — and the
#   generator turns it into catalog prose, without a separate manual to
#   keep in sync.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import parse_block, parse_text, parse_python_text


class TestParsing(unittest.TestCase):
    # @subcategory Rust
    # @feature Annotate Rust tests
    # @description Rust tests are annotated with `//!` file headers and `///`
    #   blocks above `#[test]` functions. The tags are `@category`,
    #   `@category_desc`, `@subcategory`, `@feature`, `@description`, and
    #   `@case`. A file header sets the category, feature, and description
    #   defaults once — e.g. `//! @category Files` — and each test adds only
    #   its case, e.g. `/// @case Reads a file` directly above its `#[test]`.
    #   A block attaches only to the test immediately below it; header fields
    #   are inherited, and long text continues across consecutive comment
    #   lines.
    # @case Long annotation text continues across consecutive comment lines, joined with a single space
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

    # @subcategory Rust
    # @feature Annotate Rust tests
    # @case Plain prose inside a block is ignored, and repeating a tag replaces the earlier value — the last tag wins
    def test_prose_without_tag_ignored_and_last_tag_wins(self):
        block = parse_block(
            ["/// stray prose", "/// @feature First", "/// @feature Second"],
            "///",
        )
        self.assertEqual(block, {"feature": "Second"})

    # @subcategory Rust
    # @feature Annotate Rust tests
    # @case A block attaches only to the test immediately below it; anything else is an error, not silently ignored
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

    # @subcategory Rust
    # @feature Annotate Rust tests
    # @case Tests written as `fn`, `async fn`, `pub fn`, or `pub async fn`, including in `mod tests` and `impl`, are all recognised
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

    # @subcategory Rust
    # @feature Annotate Rust tests
    # @case A test whose `fn` cannot be parsed reports at the test's line and adds no test to the catalog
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

    # @subcategory Rust
    # @feature Annotate Rust tests
    # @case A header after the first test is not treated as a file header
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

    # @subcategory Rust
    # @feature Annotate Rust tests
    # @case A comment run with no `@tag` above a non-test is harmless prose, not an orphan error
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
    # @subcategory Python
    # @feature Annotate Python tests
    # @description Python tests use `#` comment blocks above `def test_`
    #   functions, at module level or inside classes. The tags are the same
    #   six — `@category`, `@category_desc`, `@subcategory`, `@feature`,
    #   `@description`, and `@case` — so a mixed Rust and Python tree needs
    #   no language flag. A leading `#` run acts as the file header (e.g.
    #   `# @category Files`), and a block directly above a test adds its
    #   case, e.g. `# @case Reads a file` above `def test_read():`. The same
    #   inheritance and continuation rules as Rust apply.
    # @case Module-level `def test_` functions are recognised, and a leading header run sets defaults for them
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

    # @subcategory Python
    # @feature Annotate Python tests
    # @case `def test_` methods inside classes are recognised, not only top-level functions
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

    # @subcategory Python
    # @feature Annotate Python tests
    # @case Decorators and blank lines between a block and its `def` do not break attachment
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

    # @subcategory Python
    # @feature Annotate Python tests
    # @case Python annotation text continues across consecutive `#` lines, joined with a single space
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

    # @subcategory Python
    # @feature Annotate Python tests
    # @case A header run after imports, separated from the tests, still acts as the file header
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

    # @subcategory Python
    # @feature Annotate Python tests
    # @case A Python block not directly above a test fails with a language-neutral message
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

    # @subcategory Python
    # @feature Annotate Python tests
    # @case A `def test_` without a parseable signature fails at the `def` line, in language-neutral terms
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
