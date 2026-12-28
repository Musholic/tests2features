# @category Resolution
# @category_desc Resolution merges parsed annotations into categories and features.
# @feature Annotation resolution
# @description Test blocks inherit header defaults, merge across files, and
#   deduplicate cases and backings per feature.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.parsing import parse_text
from tests2features.resolution import resolve_files


def _resolve(pairs):
    return resolve_files(
        [(path, parse_text(text)) for path, text in pairs]
    )


class TestResolution(unittest.TestCase):
    # @case Blocks inherit header defaults and override them
    def test_inheritance_and_override(self):
        cats = _resolve([
            ("a.rs",
             "//! @category Cat\n//! @feature Header feature\n"
             "//! @description Header desc\n"
             "/// @case Uses header\n#[test]\nfn inherits() {}\n"
             "/// @feature Override feature\n/// @case Overrides\n"
             "#[test]\nfn overrides() {}\n"),
        ])
        titles = {f.title for f in cats[0].features.values()}
        self.assertEqual(titles, {"Header feature", "Override feature"})
        inherited = cats[0].features[(None, "Header feature")]
        self.assertEqual(inherited.description, "Header desc")
        self.assertEqual(sorted(inherited.cases), ["Uses header"])

    # @case Cases merge and dedupe across files
    def test_merge_across_files_case_merge_and_dedupe(self):
        cats = _resolve([
            ("b.rs",
             "//! @category Cat\n//! @feature F\n//! @description D\n"
             "/// @case Same\n#[test]\nfn one() {}\n"),
            ("a.rs",
             "//! @category Cat\n//! @feature F\n"
             "/// @case Same\n#[test]\nfn two() {}\n"
             "/// @case Same\n#[test]\nfn two() {}\n"),
        ])
        feature = cats[0].features[(None, "F")]
        self.assertEqual(feature.description, "D")
        backings = feature.cases["Same"]
        self.assertEqual(
            [(b.path, b.name) for b in backings],
            [("a.rs", "two"), ("b.rs", "one")],
        )

    # @case A description on a second file counts
    def test_description_defined_on_second_file_counts(self):
        # Second file supplies the description the first file lacks.
        cats = _resolve([
            ("a.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @case A\n#[test]\nfn first() {}\n"),
            ("b.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @description D\n/// @case B\n"
             "#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(len(cats), 1)
        feature = cats[0].features[(None, "F")]
        self.assertEqual(feature.description, "D")
        self.assertEqual(sorted(feature.cases), ["A", "B"])
        self.assertEqual(feature.cases["A"][0].path, "a.rs")
        self.assertEqual(feature.cases["B"][0].path, "b.rs")

    # @case Category descriptions take the first seen value
    def test_category_desc_from_second_file_first_seen(self):
        cats = _resolve([
            ("a.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @description D\n/// @case A\n"
             "#[test]\nfn first() {}\n"),
            ("b.rs",
             "//! @category Cat\n//! @category_desc Cat intro\n"
             "/// @feature F\n/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(len(cats), 1)
        self.assertEqual(cats[0].description, "Cat intro")
        self.assertEqual(sorted(cats[0].features[(None, "F")].cases), ["A", "B"])

    # @case Case whitespace normalises before merging
    def test_case_whitespace_normalised_merges_and_sorts(self):
        cats = _resolve([
            ("b.rs",
             "//! @category Cat\n//! @feature F\n//! @description D\n"
             "/// @case   Same   case\n#[test]\nfn from_b() {}\n"),
            ("a.rs",
             "//! @category Cat\n//! @feature F\n"
             "/// @case Same case\n#[test]\nfn from_a() {}\n"),
        ])
        feature = cats[0].features[(None, "F")]
        self.assertEqual(list(feature.cases), ["Same case"])
        self.assertEqual(
            [(b.path, b.name) for b in feature.cases["Same case"]],
            [("a.rs", "from_a"), ("b.rs", "from_b")],
        )

    # @case Header-only descriptions fill the first resolving test
    def test_header_only_description_and_category_desc_fill_first_resolving_test(self):
        cats = _resolve([
            ("a.rs",
             "//! @category_desc Header intro\n"
             "//! @description Header desc\n"
             "/// @category Cat\n/// @feature F\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(len(cats), 1)
        self.assertEqual(cats[0].description, "Header intro")
        self.assertEqual(cats[0].features[(None, "F")].description, "Header desc")

    # @case Header-only descriptions wait for a resolved test
    def test_header_only_description_waits_for_fully_resolved_test(self):
        cats = _resolve([
            ("a.rs",
             "//! @description HeaderD\n"
             "/// @feature F\n/// @case A\n#[test]\nfn first() {}\n"
             "/// @category Cat\n/// @feature F\n/// @description TestD\n"
             "/// @case B\n#[test]\nfn second() {}\n"),
        ])
        self.assertEqual(len(cats), 1)
        self.assertEqual(cats[0].features[(None, "F")].description, "HeaderD")

    # @case Header feature descriptions resolve across files
    def test_header_feature_description_without_category_resolves_across_files(self):
        cats = _resolve([
            ("a.rs",
             "//! @feature F\n//! @description Header desc\n"),
            ("b.rs",
             "/// @category Cat\n/// @feature F\n/// @case A\n"
             "#[test]\nfn t() {}\n"),
        ])
        self.assertEqual(len(cats), 1)
        self.assertEqual(cats[0].features[(None, "F")].description, "Header desc")

    # @case Duplicate backings under different features create no feature
    def test_duplicate_backing_different_feature_creates_no_feature(self):
        cats = _resolve([
            ("a.rs",
             "//! @category Cat\n"
             "/// @feature F\n/// @description D\n/// @case A\n"
             "#[test]\nfn dup() {}\n"
             "/// @feature G\n/// @description G desc\n/// @case B\n"
             "#[test]\nfn dup() {}\n"),
        ])
        self.assertEqual(set(cats[0].features), {(None, "F")})
        self.assertEqual(sorted(cats[0].features[(None, "F")].cases), ["A"])
