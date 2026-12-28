# @category Generating the catalog
# @category_desc One small command turns a tree of annotated tests into
#   AsciiDoc fragments and a template. Point it at directories, globs, or
#   single files; it finds Rust and Python tests, validates, and writes
#   header and part fragments under an output directory — or nothing, if
#   anything is wrong.
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tests2features.discovery import discover


class TestDiscovery(unittest.TestCase):
    # @feature Find your test files
    # @description Directories are walked recursively and globs expanded
    #   for `.rs` and `.py` files. Results are sorted and deduplicated,
    #   `.git` and `target` are pruned, and language is chosen by
    #   extension.
    # @case Directories, globs, and direct files expand to one sorted, deduplicated list of `.rs` and `.py` paths, pruning `.git` and `target`
    def test_recursive_prune_sorted_dedupe_and_glob(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "b").mkdir()
            (root / "b" / "z.rs").write_text("")
            (root / "b" / "z.py").write_text("")
            (root / "a.rs").write_text("")
            (root / "a.py").write_text("")
            (root / ".git" / "nested").mkdir(parents=True)
            (root / ".git" / "nested" / "hidden.rs").write_text("")
            (root / ".git" / "nested" / "hidden.py").write_text("")
            (root / "target").mkdir()
            (root / "target" / "gen.rs").write_text("")
            (root / "target" / "gen.py").write_text("")
            found = discover(
                [str(root), str(root / "b" / "z.rs"), str(root / "*.rs"), str(root / "*.py")]
            )
            rel = [Path(p).relative_to(root).as_posix() for p in found]
            self.assertEqual(rel, ["a.py", "a.rs", "b/z.py", "b/z.rs"])
            self.assertEqual(found, sorted(found))
