# @category Organising the catalog
# @category_desc Features are grouped, merged, and sorted deterministically,
#   so tests spread across files still read as one coherent catalog. Write
#   shared context once and repeat only what changes.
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
    # @feature Write once, reuse everywhere
    # @description A file header sets category, feature, and description
    #   defaults once; test blocks inherit missing fields and may override
    #   them. Descriptions may be defined on any file or test backing the
    #   feature, and header-only values wait for a test that fully resolves
    #   them.
    # @case Test blocks inherit header defaults, and override only the fields they change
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

    # @feature Merge tests into one feature, without duplicates
    # @description Tests sharing a category, subcategory, and feature title
    #   merge into one feature wherever they live. Identical cases — after
    #   whitespace normalisation — become one bullet, and duplicate backing
    #   tests appear once.
    # @case Tests for the same feature in different files merge into one feature, cases and all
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

    # @feature Write once, reuse everywhere
    # @case A description defined on a second file counts — it need not be on the first file backing the feature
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

    # @feature Write once, reuse everywhere
    # @case A category description defined on a second file counts, taken once — the first seen value wins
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

    # @feature Merge tests into one feature, without duplicates
    # @case Cases differing only in whitespace merge into one bullet and sort deterministically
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

    # @feature Write once, reuse everywhere
    # @case Header-only descriptions fill the first test that fully resolves the feature or category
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

    # @feature Write once, reuse everywhere
    # @case Header-only descriptions wait: they are only used once a test resolves feature and category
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

    # @feature Write once, reuse everywhere
    # @case A header that names a feature and description but no category still resolves, once a test supplies the category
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

    # @feature Merge tests into one feature, without duplicates
    # @case A duplicate backing test under a different feature creates no feature — the first occurrence wins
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
