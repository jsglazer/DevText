"""Command line entry point."""

import argparse
import sys
from pathlib import Path

from devtext import __version__


def main() -> int:
    parser = argparse.ArgumentParser(prog="devtext", description="A modal Markdown writing app.")
    parser.add_argument("file", nargs="?", type=Path, help="the file to edit; it is created when you save")
    parser.add_argument("--styles", action="store_true", help="edit your stylesheet")
    parser.add_argument("--version", action="version", version=f"DevText {__version__}")
    arguments = parser.parse_args()

    from devtext.app import run

    return run(arguments.file, arguments.styles)


if __name__ == "__main__":
    sys.exit(main())
