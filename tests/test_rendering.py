# @category Rendering
# @category_desc Rendering turns resolved features into AsciiDoc.
# @feature Catalog rendering
# @description Resolved categories and features render as sorted headings,
#   case bullets, and footnotes with optional base-url links.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import parse_text
from tests2features.rendering import render
from tests2features.resolution import resolve_files


def _render(pairs, base_url=None):
    cats = resolve_files([(p, parse_text(t)) for p, t in pairs])
    return render(cats, base_url=base_url)


class TestRendering(unittest.TestCase):
    # @case Base-url footnotes link to source lines
    def test_base_url_link_format(self):
        out = _render(
            [("tests/x.rs",
              "//! @category Cat\n//! @feature F\n//! @description D\n"
              "/// @case C\n#[test]\nfn my_test() {}\n")],
            base_url="https://example.com/repo/",
        )
        self.assertIn(
            "footnote:[`tests/x.rs`: link:https://example.com/repo/tests/x.rs#L6[`my_test`]]",
            out,
        )

    # @case Direct features sort before subcategorized ones
    def test_direct_feature_before_subcategorized_and_heading_levels(self):
        out = _render([
            ("a.rs",
             "//! @category Cat\n//! @subcategory Sub\n//! @feature Sub feature\n"
             "//! @description D\n/// @case S\n#[test]\nfn s() {}\n"),
            ("b.rs",
             "//! @category Cat\n//! @feature Direct feature\n"
             "//! @description D\n/// @case Z\n#[test]\nfn z() {}\n"),
        ])
        self.assertLess(out.index("=== Direct feature"), out.index("=== Sub"))
        self.assertLess(out.index("=== Sub"), out.index("==== Sub feature"))
        self.assertEqual(out.count("== Cat"), 1)

    # @case Category descriptions render once per category
    def test_category_only_header_category_desc_renders_once(self):
        out = _render([
            ("a.rs",
             "//! @category Cat\n//! @category_desc Cat intro.\n"
             "/// @feature Alpha\n/// @description Alpha desc\n"
             "/// @case A\n#[test]\nfn a() {}\n"),
            ("b.rs",
             "//! @category Cat\n//! @category_desc Cat intro.\n"
             "/// @feature Beta\n/// @description Beta desc\n"
             "/// @case B\n#[test]\nfn b() {}\n"),
        ])
        self.assertEqual(out.count("Cat intro."), 1)
        self.assertLess(out.index("== Cat"), out.index("Cat intro."))
        self.assertLess(out.index("Cat intro."), out.index("=== Alpha"))
        self.assertIn("=== Beta", out)

    # @case Case-less features footnote on the description
    def test_no_case_description_footnote_inserts_period_and_sorts(self):
        out = _render([
            ("b.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @description What it does\n"
             "#[test]\nfn b_test() {}\n"),
            ("a.rs",
             "//! @category Cat\n"
             "/// @feature F\n#[test]\nfn a_test() {}\n"),
        ])
        self.assertIn(
            "What it does.footnote:[`a.rs`: `a_test`; `b.rs`: `b_test`]",
            out,
        )
        self.assertNotIn("* ", out)

    # @case Period-ended descriptions get no double period
    def test_period_ended_description_no_double_period(self):
        out = _render([
            ("a.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @description Done.\n"
             "#[test]\nfn only() {}\n"),
        ])
        self.assertIn("Done.footnote:[`a.rs`: `only`]", out)
        self.assertNotIn("Done..footnote", out)

    # @case Period-ended cases get no double punctuation
    def test_case_ending_with_period_no_double_punctuation(self):
        out = _render([
            ("a.rs",
             "//! @category Cat\n"
             "//! @feature F\n//! @description D\n"
             "/// @case Done.\n#[test]\nfn only() {}\n"),
        ])
        self.assertIn("* Done.footnote:[`a.rs`: `only`]", out)
        self.assertNotIn("* Done..footnote", out)

    # @case Cases sort and case-less tests footnote the description
    def test_cases_sorted_and_no_case_footnote_on_description(self):
        out = _render([
            ("a.rs",
             "//! @category Cat\n//! @feature F\n//! @description Desc\n"
             "/// @case Zulu\n#[test]\nfn z() {}\n"
             "/// @feature F\n#[test]\nfn un_cased() {}\n"
             "/// @case Alpha\n#[test]\nfn a() {}\n"),
        ])
        self.assertLess(out.index("* Alpha."), out.index("* Zulu."))
        self.assertIn("Desc.footnote:[`a.rs`: `un_cased`]", out)
