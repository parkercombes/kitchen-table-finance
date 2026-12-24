"""Read and check `settings.yaml`."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

import yaml

from ktf.errors import Stop, stop_if


@dataclass(frozen=True)
class Format:
    name: str
    date: str
    date_style: str
    description: str
    amount: str
    money_out_is_positive: bool

    @property
    def columns(self) -> tuple[str, str, str]:
        return (self.date, self.description, self.amount)

    @property
    def sign(self) -> int:
        """Multiply a file's amount by this, so that money out is negative."""
        return -1 if self.money_out_is_positive else 1


@dataclass(frozen=True)
class Settings:
    history_start: dt.date
    closing_day: int
    accounts: dict[str, Format]


def _format(name: str, given: object, problems: list[str]) -> Format | None:
    where = f"format {name}"
    if not isinstance(given, dict):
        problems.append(f"{where} is empty")
        return None
    date = given.get("date")
    if not isinstance(date, dict):
        date = {}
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
    return Format(name, *values.values(), given.get("money_out") == "positive")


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

    problems: list[str] = []
    start = given.get("history_start")
    if not isinstance(start, dt.date) or isinstance(start, dt.datetime):
        problems.append("`history_start` must be a date such as 2026-06-01")
    day = given.get("closing_day", 10)
    if isinstance(day, bool) or not isinstance(day, int) or not 1 <= day <= 28:
        problems.append("`closing_day` must be a number from 1 to 28")

    formats = given.get("formats")
    if not isinstance(formats, dict) or not formats:
        problems.append("`formats` must describe at least one bank's file")
        formats = {}
    known = {str(name): _format(str(name), value, problems) for name, value in formats.items()}

    accounts: dict[str, Format] = {}
    listed = given.get("accounts")
    if not isinstance(listed, list) or not listed:
        problems.append("`accounts` must list at least one account")
        listed = []
    for item in listed:
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip():
            problems.append("every account needs a `name`")
            continue
        if name != name.strip() or name.startswith((".", "~")) or set(name) & set('/\\:*?"<>|'):
            problems.append(f"account {name!r} is also a folder name, so it needs plainer text")
        if name.casefold() in {other.casefold() for other in accounts}:
            problems.append(f"account {name} is listed twice")
        if item.get("format") not in known:
            problems.append(f"account {name} needs a `format` that is listed under `formats`")
        else:
            accounts[name] = known[item["format"]]
    if problems:
        try:
            stop_if(problems)
        except Stop as error:
            raise Stop(f"settings.yaml needs a fix:\n{error}") from None
    return Settings(start, day, accounts)
