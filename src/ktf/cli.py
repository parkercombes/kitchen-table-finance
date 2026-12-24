"""The `ktf` command."""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

from ktf import __version__, report, update, web
from ktf.errors import Stop


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ktf", description="Kitchen Table Finance")
    parser.add_argument("--version", action="version", version=f"ktf {__version__}")
    parser.add_argument(
        "--home", type=Path, help="your private folder (or set KTF_HOME to its location)"
    )
    commands = parser.add_subparsers(dest="command", title="commands")
    today = argparse.ArgumentParser(add_help=False)
    today.add_argument(
        "--today", type=dt.date.fromisoformat, metavar="DATE", help="act as if today were DATE"
    )
    commands.add_parser(
        "update", parents=[today], help="import new files and refresh the spreadsheet"
    )
    serve = commands.add_parser("serve", parents=[today], help="show the budget in your browser")
    serve.add_argument("--no-open", action="store_true", help="print the address only")
    return parser


def _home(given: Path | None) -> Path:
    home = given or (Path(os.environ["KTF_HOME"]) if os.environ.get("KTF_HOME") else None)
    if home is None:
        raise Stop("Say where your private folder is, with --home FOLDER or KTF_HOME.")
    if not home.is_dir():
        raise Stop(f"There is no folder at {home}.")
    return home


def _show(result: update.Result, home: Path) -> None:
    print(
        f"Imported {report.count(result.files, 'file')} with "
        f"{report.count(result.added, 'new transaction')}, and saved "
        f"{report.count(result.changes, 'edit')}."
    )
    for month in result.months[:2]:
        print(f"{month.title}: {month.total.status}")
    if result.questions:
        print(f"{report.count(result.questions, 'question')} on the Review sheet.")
    for warning in result.warnings:
        print(warning)
    print(f"Your spreadsheet is {home / update.BOOK}")


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    given = parser.parse_args(argv)
    if not given.command:
        parser.print_help()
        return 0
    try:
        home = _home(given.home)
        if given.command == "update":
            _show(update.run(home, given.today or report.today()), home)
        else:
            web.serve(home, given.today, not given.no_open)
    except Stop as stop:
        saved = ", and nothing was saved" if given.command == "update" else ""
        print(f"ktf stopped{saved}.\n{stop}", file=sys.stderr)
        return 1
    except OSError as error:
        where = f" ({error.filename})" if error.filename else ""
        print(
            f"ktf stopped: {error.strerror or error}{where}. Fix this, then run it again. "
            "Nothing is counted twice.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
