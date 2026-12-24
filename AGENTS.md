# Agent instructions

Last verified: 2026-12-23

Read the [README](README.md), [Design brief](docs/DESIGN-BRIEF.md), [Architecture](docs/ARCHITECTURE.md), and the "Next step" line in the [Roadmap](docs/ROADMAP.md) before you change anything.

## Rules

- Never put real financial data in this repository. Use invented people, `Example Bank`, and round amounts.
- Never write to a Tiller workbook. Open a downloaded copy as read-only.
- Never ask for, store, or print a password, setup token, or access URL.
- Never work around a CAPTCHA, two-factor prompt, or login check. Stop and ask the person.
- Store money as whole cents. Do not use floating point.
- Stop with a clear message when data is missing or unclear. Do not guess.
- Do not build on a `proposed` decision. Ask for approval first.
- Do not describe planned behavior as working.

## Working through the roadmap

1. Take the next `todo` item whose earlier work is done.
2. Run the check in its "Done when" column.
3. Change its status only if the check passes.
4. Update the "Next step" line and any page whose facts changed.
5. Record new design choices in [Decisions](docs/DECISIONS.md).
6. Add a line to the [Changelog](CHANGELOG.md).
