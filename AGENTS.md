# Agent instructions

Last verified: 2026-12-24

The [Design brief](docs/DESIGN-BRIEF.md) sets the scope, and the "Next step" line in the [Roadmap](docs/ROADMAP.md) says what comes next. [Working with AI](docs/WORKING-WITH-AI.md) explains how a task is handed over and checked.

K0 and K1 are built. The [K1 acceptance tests](tests/acceptance/k1/README.md) were approved on 2026-12-23 and stay locked. K2 uses real bank data, so do not start it until the maintainer says so.

Run `scripts/check.sh` before you call work finished. The [README](README.md#work-on-the-code) shows the setup. Two tests cannot pass inside the sandbox, as [What the sandbox covers](docs/WORKING-WITH-AI.md#what-the-sandbox-covers) explains. Report them, and rely on the pull request's checks for those two.

## Rules

- Use only made-up data here: invented people, `Example Bank`, and round amounts. This repository is public, so anything pushed is exposed for good.
- Do not open a household's private folder or real bank files, even to debug. Their contents would end up in the session transcript. Ask for the column names or a made-up row instead.
- Open a Tiller workbook only as a downloaded, read-only copy. It is the fallback if `ktf` is wrong.
- Do not ask for, store, or print a password, setup token, or access URL. A transcript cannot be unread.
- Stop at a CAPTCHA, two-factor prompt, or login check and ask the person. Getting around one can lock their account.
- Store money as whole cents, because floating point loses pennies.
- When data is missing or unclear, stop with a clear message. The exception is an unreadable amount: flag it, import the other rows, and withhold the month's total. A wrong total that looks right is the worst failure in this project.
- Read file columns by name, never by position, because a guessed column gives believable wrong numbers.
- Do not delete a budget line because it looks unused. Ask, because it may be paid from somewhere `ktf` cannot see.
- Build only on `accepted` decisions. A `proposed` one can still change.
- Describe planned behavior as planned, so readers know what works today.
- Do not edit an approved acceptance test to make it pass. If one looks wrong, stop and say why.
- Leave merging to the maintainer.

## Finishing a piece of work

Change a roadmap item's status only when its "Done when" check passes. In the same change, update the "Next step" line, any page whose facts changed, and the [Changelog](CHANGELOG.md). Record new design choices in [Decisions](docs/DECISIONS.md).
