"""Check headings, code fences, and local links in the Markdown files."""

from __future__ import annotations

import re
import sys
from pathlib import Path

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
SKIP = {".git", ".venv", "node_modules", ".pytest_cache"}


def split_fences(text: str) -> tuple[list[tuple[int, str]], bool]:
    """Return the lines outside code blocks, and whether a block was left open."""
    lines, fence = [], ""
    for number, line in enumerate(text.splitlines(), start=1):
        mark = re.match(r"^\s*(`{3,}|~{3,})", line)
        if fence:
            if mark and mark[1].startswith(fence) and line.strip() == mark[1]:
                fence = ""
        elif mark:
            fence = mark[1]
        else:
            lines.append((number, line))
    return lines, bool(fence)


def anchors(text: str) -> set[str]:
    found: set[str] = set()
    for _, line in split_fences(text)[0]:
        if match := HEADING.match(line):
            words = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", match[2]).lower()
            slug = re.sub(r"[^\w\- ]", "", words).replace(" ", "-")
            candidate, count = slug, 0
            while candidate in found:
                count += 1
                candidate = f"{slug}-{count}"
            found.add(candidate)
    return found


def check(root: Path) -> list[str]:
    problems = []
    for path in sorted(root.rglob("*.md")):
        label = path.relative_to(root)
        if SKIP & set(label.parts):
            continue
        text = path.read_text(encoding="utf-8")
        lines, left_open = split_fences(text)
        if left_open:
            problems.append(f"{label}: a code block is not closed")
        level = titles = 0
        for number, line in lines:
            if match := HEADING.match(line):
                new = len(match[1])
                titles += new == 1
                if new > level + 1:
                    problems.append(f"{label}:{number}: heading skips a level")
                level = new
            for target in LINK.findall(re.sub(r"`[^`]*`", "", line)):
                if re.match(r"[a-z][a-z0-9+.-]*:", target, re.IGNORECASE):
                    continue
                name, _, fragment = target.partition("#")
                linked = (path.parent / name).resolve() if name else path
                if not linked.exists():
                    problems.append(f"{label}:{number}: broken link to {target}")
                elif (
                    fragment
                    and linked.suffix == ".md"
                    and fragment not in anchors(linked.read_text(encoding="utf-8"))
                ):
                    problems.append(f"{label}:{number}: no heading for {target}")
        if titles != 1:
            problems.append(f"{label}: expected one title, found {titles}")
    return problems


def main() -> int:
    problems = check(Path(__file__).resolve().parent.parent)
    if problems:
        print("\n".join(problems))
        return 1
    print("documentation check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
