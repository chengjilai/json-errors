"""json-errors — report every JSON mistake in a file, with carets.

SPDX-License-Identifier: Apache-2.0

Usage:
    json-errors FILE          # report all errors; exit 1 if any
    json-errors --dump FILE   # report errors and print the recovered tree
    json-errors --tokens FILE # dump the token stream
"""

import argparse
import pprint
import sys

from . import __version__
from .parser import dump_tokens, parse, render_errors


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="json-errors", description=__doc__)
    ap.add_argument("file", help="path to a JSON file")
    ap.add_argument(
        "--dump", action="store_true", help="also print the recovered (partial) tree"
    )
    ap.add_argument("--tokens", action="store_true", help="dump the token stream")
    ap.add_argument("--version", action="version", version=__version__)
    args = ap.parse_args(argv)

    try:
        with open(args.file) as f:
            text = f.read()
    except OSError as e:
        ap.error(f"cannot read {args.file}: {e}")

    if args.tokens:
        dump_tokens(text)
        return 0

    tree, errors = parse(text)
    if errors:
        print(render_errors(errors, text))
        if args.dump:
            print("\nrecovered (partial) tree:")
            pprint.pprint(tree, width=60)
        return 1
    pprint.pprint(tree, width=60)
    return 0


if __name__ == "__main__":
    sys.exit(main())
