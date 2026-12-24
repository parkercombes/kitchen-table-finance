"""Read and check `settings.yaml`."""

from __future__ import annotations

import datetime as dt
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from ktf.errors import Stop, stop_if
from ktf.money import tidy


@dataclass(frozen=True)
class Format:
    name: str
    date: str
    date_style: str
    description: str
    amount: str
    money_out_is_positive: bool
    left_out: tuple[str, frozenset[str]] | None = None  # a column, and values that skip a row
    keeps_all: bool = False  # the person says that this bank file never needs `leave_out`

    @property
    def columns(self) -> tuple[str, ...]:
        extra = (self.left_out[0],) if self.left_out else ()
        return (self.date, self.description, self.amount, *extra)

    @property
    def sign(self) -> int:
        """Multiply a file's amount by this, so that money out is negative."""
        return -1 if self.money_out_is_positive else 1


@dataclass(frozen=True)
class Settings:
    history_start: dt.date
    closing_day: int
    accounts: dict[str, tuple[Format, ...]]  # an account has more if its bank changed its file


def _unknown(given: dict, known: str, where: str) -> list[str]:
    """An ignored setting would look as if it worked, so name it instead."""
    return [f"{where} has an unknown setting `{key}`" for key in given if key not in known.split()]


def _left_out(given: object, where: str, problems: list[str]) -> tuple[str, frozenset[str]] | None:
    if given is None or given == "none":
        return None
    column = given.get("column") if isinstance(given, dict) else None
    values = given.get("values") if isinstance(given, dict) else None
    if not isinstance(column, str) or not isinstance(values, list) or not values:
        problems.append(f"{where}: `leave_out` needs a `column` and a list of `values`")
        return None
    if not all(isinstance(value, str) for value in values):
        problems.append(
            f"{where}: put quotes around each of the `leave_out` values, such as ['Yes'], "
            "because YAML reads some plain words and numbers as something else"
        )
        return None
    problems += _unknown(given, "column values", f"{where}: `leave_out`")
    return column, frozenset(value.strip().casefold() for value in values)


def _format(name: str, given: object, problems: list[str]) -> Format | None:
    where = f"format {name}"
    if not isinstance(given, dict):
        problems.append(f"{where} is empty")
        return None
    problems += _unknown(given, "date description amount money_out leave_out", where)
    left_out = _left_out(given.get("leave_out"), where, problems)
    date = given.get("date")
    if not isinstance(date, dict):
        date = {}
    problems += _unknown(date, "column style", f"{where}: `date`")
    values = {
        "date: column": date.get("column"),
        "date: style": date.get("style"),
        "description": given.get("description"),
        "amount": given.get("amount"),
    }
    missing = [key for key, value in values.items() if not isinstance(value, str) or not value]
    problems += [f"{where} needs `{key}`" for key in missing]
    if given.get("money_out") not in ("negative", "positive"):
        problems.append(f"{where} needs `money_out`, either negative or positive")
    if missing:
        return None
    if len({values["date: column"], values["description"], values["amount"]}) < 3:
        problems.append(f"{where} uses one column for two things")
    keeps_all = given.get("leave_out") == "none"
    positive = given.get("money_out") == "positive"
    return Format(name, *values.values(), positive, left_out, keeps_all)


def load(home: Path) -> Settings:
    path = home / "settings.yaml"
    try:
        given = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Stop(f"There is no settings.yaml in {home}.") from None
    except (yaml.YAMLError, UnicodeDecodeError) as error:
        raise Stop(f"settings.yaml cannot be read: {error}") from None
    if not isinstance(given, dict):
        raise Stop("settings.yaml is empty.")

    problems = _unknown(given, "history_start closing_day accounts formats", "the file")
    start = given.get("history_start")
    if not isinstance(start, dt.date) or isinstance(start, dt.datetime):
        problems.append("`history_start` must be a date such as 2026-06-01")
    elif start.day != 1:
        problems.append("`history_start` must be the first day of a month")
    day = given.get("closing_day", 10)
    if isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= 28:
        problems.append("`closing_day` must be a number from 1 to 28")

    formats = given.get("formats")
    if not isinstance(formats, dict) or not formats:
        problems.append("`formats` must describe at least one bank's file")
        formats = {}
    known = {str(name): _format(str(name), value, problems) for name, value in formats.items()}

    accounts: dict[str, tuple[Format, ...]] = {}
    listed = given.get("accounts")
    if not isinstance(listed, list) or not listed:
        problems.append("`accounts` must list at least one account")
        listed = []
    for item in listed:
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip():
            problems.append("every account needs a `name`")
            continue
        problems += _unknown(item, "name format", f"account {name}")
        if name != tidy(name) or name.startswith((".", "~")) or set(name) & set('/\\:*?"<>|'):
            problems.append(f"account {name!r} is also a folder name, so it needs plainer text")
        if name.casefold() in {other.casefold() for other in accounts}:
            problems.append(f"account {name} is listed twice")
        chosen = item.get("format")
        chosen = chosen if isinstance(chosen, list) else [chosen]
        if not chosen or any(str(one) not in known for one in chosen):
            problems.append(f"account {name} needs a `format` that is listed under `formats`")
        else:
            accounts[unicodedata.normalize("NFC", name)] = tuple(known[str(one)] for one in chosen)
    if problems:
        try:
            stop_if(problems)
        except Stop as error:
            raise Stop(f"settings.yaml needs a fix:\n{error}") from None
    return Settings(start, day, accounts)
