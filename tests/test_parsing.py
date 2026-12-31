# @topic Annotating Tests
# @desc Documentation lives next to the tests that prove it. Write a
#   short annotation block above a test — in Rust or Python — and the
#   generator turns it into catalog prose, without a separate manual to
#   keep in sync.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import python, rust
from tests2features.parsing import parse_block


class TestParsing(unittest.TestCase):
    # @topic Annotate Rust tests
    # @desc Rust tests are annotated with `//!` file headers and `///`
    #   blocks. The tags are `@topic`, `@desc`, and `@case`. The first
    #   `//!` run opens the topic chain once — e.g. `//! @topic Files` —
    #   and each later `///` block adds to it, e.g. `/// @case Reads a
    #   file`. Long text continues across consecutive comment lines, and
    #   a repeated `@topic` title reuses the file's existing topic.
    #
    # [source,rust]
    # ----
    # //! @topic Filesystem
    # //! @desc Safe file reading and atomic writes.
    #
    # /// @topic Reads
    # /// @desc Reading file contents into memory.
    # /// @case Reads a UTF-8 file to completion
    # #[test]
    # fn test_read_file() {
    #     // ...
    # }
    # ----
    # @case Long annotation text continues across consecutive comment lines, joined with a single space
    def test_continuation_and_generic_tags(self):
        parsed = rust.parse(
            "//! @topic  Cat\n"
            "//!   extra words\n"
            "//! @desc Desc\n"
            "//! @case One\n"
            "//!   two\n"
        )
        header = parsed.header
        self.assertEqual(header["topic"], "Cat extra words")
        self.assertEqual(header["desc"], "Desc")
        self.assertEqual(header["case"], "One two")
        self.assertEqual(header.line, 1)

    # @topic Annotate Rust tests
    # @case Plain prose inside a block is ignored, and repeating a tag replaces the earlier value — the last tag wins
    def test_prose_without_tag_ignored_and_last_tag_wins(self):
        block = parse_block(
            ["/// stray prose", "/// @topic First", "/// @topic Second"],
            "///",
        )
        self.assertEqual(block, {"topic": "Second"})

    # @topic Annotate Rust tests
    # @case Blocks are recorded in line order, each with the start line of its comment run
    def test_blocks_recorded_in_line_order_with_block_line(self):
        parsed = rust.parse(
            "/// @case A\n"
            "fn a() {}\n"
            "\n"
            "/// @topic B\n"
            "/// @case B case\n"
            "fn b() {}\n"
        )
        self.assertEqual(
            [(t.annotations, t.block_line) for t in parsed.tests],
            [({"case": "A"}, 1), ({"topic": "B", "case": "B case"}, 4)],
        )

    # @topic Annotate Rust tests
    # @case A `///` run with no `@tag` is ignored, not recorded as a test
    def test_tagless_run_ignored(self):
        parsed = rust.parse(
            "/// just prose\n"
            "fn helper() {}\n"
            "/// @case A\n"
            "fn a() {}\n"
        )
        self.assertEqual(
            [(t.annotations, t.block_line) for t in parsed.tests],
            [({"case": "A"}, 3)],
        )

    # @topic Annotate Rust tests
    # @case The first `//!` run is the file header; later `//!` runs are ignored
    def test_first_bang_run_is_header_later_runs_ignored(self):
        parsed = rust.parse(
            "//! @topic A\n"
            "/// @case B\n"
            "//! @topic Late\n"
            "/// @case C\n"
        )
        self.assertEqual(parsed.header["topic"], "A")
        self.assertEqual(parsed.header.line, 1)
        self.assertEqual(
            [(t.annotations, t.block_line) for t in parsed.tests],
            [({"case": "B"}, 2), ({"case": "C"}, 4)],
        )

    # @case Verbatim @desc continuations lose their common leading indent
    def test_desc_continuations_dedent_to_common_indent(self):
        block = parse_block(
            [
                "# @desc Example:",
                "#   ```python",
                "#   def greet():",
                "#       print('hi')",
                "#   ```",
            ],
            "#",
        )
        self.assertEqual(
            block["desc"],
            "Example:\n```python\ndef greet():\n    print('hi')\n```",
        )


class TestPythonParsing(unittest.TestCase):
    # @topic Annotate Python tests
    # @desc Python tests use `#` comment blocks, at module level or
    #   inside classes. The tags are the same three — `@topic`, `@desc`,
    #   and `@case` — so a mixed Rust and Python tree needs no language
    #   flag. The first `#` run acts as the file header (e.g.
    #   `# @topic Files`), and each later `#` block adds to the chain.
    #   The same continuation rules as Rust apply.
    #
    # [source,python]
    # ----
    # # @topic Parsing
    # # @desc Reading structured annotations from test source files.
    #
    # import unittest
    #
    # class TestParsing(unittest.TestCase):
    #     # @topic Header rules
    #     # @case Supports both module-level and class-level test blocks
    #     def test_blocks(self):
    #         pass
    # ----
    # @case The first `#` run is the file header and later blocks become tests, in line order
    def test_python_header_and_module_level_test(self):
        parsed = python.parse(
            "# @topic Parsing\n"
            "# @desc Annotation parsing for the catalog generator.\n"
            "\n"
            "import os\n"
            "\n"
            "# @case Module-level pytest function\n"
            "def test_module_level():\n"
            "    pass\n"
        )
        header = parsed.header
        self.assertEqual(header["topic"], "Parsing")
        self.assertEqual(header["desc"], "Annotation parsing for the catalog generator.")
        self.assertEqual(header.line, 1)
        tests = parsed.tests
        self.assertEqual(
            [(t.annotations, t.block_line) for t in tests],
            [({"case": "Module-level pytest function"}, 6)],
        )

    # @topic Annotate Python tests
    # @case `#` blocks inside classes are recognised, not only at module level
    def test_python_block_inside_class(self):
        parsed = python.parse(
            "# @topic Suite\n"
            "def test_a():\n"
            "    pass\n"
            "import unittest\n"
            "\n"
            "class TestSuite(unittest.TestCase):\n"
            "    # @topic Class-based suite\n"
            "    def test_method(self):\n"
            "        pass\n"
        )
        tests = parsed.tests
        self.assertEqual(
            [(t.annotations, t.block_line) for t in tests],
            [({"topic": "Class-based suite"}, 7)],
        )

    # @topic Annotate Python tests
    # @case Python annotation text continues across consecutive `#` lines, joined with a single space
    def test_python_continuation_lines(self):
        parsed = python.parse(
            "# @topic Cat\n"
            "#   extra words\n"
            "\n"
            "import os\n"
            "# @case One\n"
            "#   two\n"
            "def test_t():\n"
            "    pass\n"
        )
        self.assertEqual(parsed.header["topic"], "Cat extra words")
        self.assertEqual(parsed.tests[0].annotations, {"case": "One two"})

    # @topic Annotate Python tests
    # @case A header run after imports, separated from the tests, still acts as the file header
    def test_python_header_after_imports(self):
        parsed = python.parse(
            "# @topic Parsing\n"
            "# @desc Annotation parsing.\n"
            "\n"
            "import os\n"
            "\n"
            "def test_x():\n"
            "    pass\n"
        )
        self.assertEqual(parsed.header["topic"], "Parsing")
        self.assertEqual(parsed.tests, [])

    # @topic Annotate Python tests
    # @case A `#` run with no `@tag` is ignored, not recorded as a test
    def test_python_tagless_run_ignored(self):
        parsed = python.parse(
            "# just prose\n"
            "def helper():\n"
            "    pass\n"
            "# @case A\n"
            "def test_a():\n"
            "    pass\n"
        )
        self.assertEqual(
            [(t.annotations, t.block_line) for t in parsed.tests],
            [({"case": "A"}, 4)],
        )


if __name__ == "__main__":
    unittest.main()