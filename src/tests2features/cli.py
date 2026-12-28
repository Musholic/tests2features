"""CLI entry point: positional inputs, ``--output``, optional ``--base-url``."""

import argparse
import sys

from . import discovery, parsing, rendering, resolution, validation


def main(argv=None):
    parser = argparse.ArgumentParser(prog="tests2features")
    parser.add_argument("inputs", nargs="+", help="directories or file patterns")
    parser.add_argument("--output", required=True, help="target AsciiDoc file")
    parser.add_argument("--base-url", default=None, help="repository base URL")
    args = parser.parse_args(argv)

    parsed_files = []
    for path in discovery.discover(args.inputs):
        with open(path, encoding="utf-8") as handle:
            text = handle.read()
        parsed = (
            parsing.parse_python_text(text)
            if discovery.is_python(path)
            else parsing.parse_text(text)
        )
        parsed_files.append((discovery.relative_posix(path), parsed))

    errors = []
    for rel_path, parsed in parsed_files:
        errors.extend(
            (rel_path, error.line, error.message) for error in parsed.errors
        )
    errors.extend(validation.validate_files(parsed_files))
    if errors:
        for path, line, message in sorted(errors, key=lambda e: (e[0], e[1])):
            print("%s:%s: %s" % (path, line, message), file=sys.stderr)
        return 1

    categories = resolution.resolve_files(parsed_files)
    with open(args.output, "w", encoding="utf-8", newline="") as handle:
        handle.write(rendering.render(categories, base_url=args.base_url))
    return 0


if __name__ == "__main__":
    sys.exit(main())
