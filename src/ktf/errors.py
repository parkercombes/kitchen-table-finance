"""The one error that a person is meant to see."""


class Stop(Exception):
    """Something is missing or unclear, so nothing was saved. The message says what to fix."""


def stop_if(problems: list[str]) -> None:
    """Stop and list every problem at once, so that a person can fix them in one go."""
    if problems:
        shown = [f"- {problem}" for problem in problems[:20]]
        if len(problems) > 20:
            shown.append(f"- and {len(problems) - 20} more")
        raise Stop("\n".join(shown))
