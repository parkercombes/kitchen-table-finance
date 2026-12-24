"""Stop private-looking files or text from entering this public repository.

Looks at every file that git tracks or would add. A clean result does not prove that
a file is safe to publish, so check what you commit.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

BLOCKED_SUFFIXES = {
    ".xls", ".xlsx", ".xlsm", ".numbers", ".csv", ".tsv", ".pdf",
    ".ofx", ".qfx", ".qbo", ".db",
}  # fmt: skip
BLOCKED_NAMES = {"settings.yaml", "edits.jsonl", ".privacy-denylist"}
PATTERNS = {
    "masked account number": re.compile(r"[x*]{3,}[ -]?\d{4}\b", re.IGNORECASE),
    "long number": re.compile(r"(?<![\w.])\d{9,}(?![\w.])"),
    "address with a sign-in inside": re.compile(r"https?://[^/\s:@]+:[^/\s@]+@"),
}
EMAIL = re.compile(r"\b([\w.%+-]+)@([\w.-]+\.[A-Za-z]{2,})\b")
SAFE_DOMAINS = {"example.com", "example.org"}


def repository_files(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    names = sorted(set(filter(None, result.stdout.split("\0"))))
    return [root / name for name in names if (root / name).is_file()]


def denied_terms(root: Path) -> list[str]:
    path = root / ".privacy-denylist"
    if not path.exists():
        return []
    lines = (line.strip().lower() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


def scan_text(text: str, terms: list[str]) -> list[tuple[int, str]]:
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        found += [(number, name) for name, pattern in PATTERNS.items() if pattern.search(line)]
        for local, domain in EMAIL.findall(line):
            if local.lower() != "noreply" and domain.lower() not in SAFE_DOMAINS:
                found.append((number, "email address"))
        if any(term in line.lower() for term in terms):
            found.append((number, "term from your denylist"))
    return found


def scan(root: Path) -> list[str]:
    terms = denied_terms(root)
    findings = []
    for path in repository_files(root):
        label = path.relative_to(root)
        if (
            path.suffix.lower() in BLOCKED_SUFFIXES
            or ".sqlite" in path.name.lower()
            or path.name.lower() in BLOCKED_NAMES
            or path.name.lower().startswith(".env")
        ):
            findings.append(f"{label}: this kind of file must not be committed")
            continue
        data = path.read_bytes()
        if b"\0" in data:
            findings.append(f"{label}: cannot check a binary file")
            continue
        text = data.decode("utf-8", errors="replace")
        findings += [f"{label}:{number}: {what}" for number, what in scan_text(text, terms)]
    return findings


def main() -> int:
    findings = scan(Path(__file__).resolve().parent.parent)
    if findings:
        print("\n".join(findings))
        return 1
    print("privacy scan clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
