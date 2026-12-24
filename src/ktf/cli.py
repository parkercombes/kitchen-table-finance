"""The `ktf` command."""

from __future__ import annotations

import argparse

from ktf import __version__


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ktf", description="Kitchen Table Finance")
    parser.add_argument("--version", action="version", version=f"ktf {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
