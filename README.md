# Kitchen Table Finance

Last verified: 2026-12-23

Kitchen Table Finance (`ktf`) will collect a household's bank transactions and Amazon orders, clean them up, and turn them into budget reports. It does this without a Tiller subscription. Your data stays in a folder on your own computer.

**Status: planning.** This repository holds documentation only. No code exists yet, and every feature described here is planned. The [roadmap](docs/ROADMAP.md) records progress.

## Why it exists

[household-finance-kit](https://github.com/parkercombes/household-finance-kit) (`hfk`) already answers "am I inside my budget?", but it needs a Tiller workbook, which means a subscription of about $80 a year. That is hard to ask of a family member who is just starting to budget.

Tiller's main job in that setup is the bank feed. `ktf` replaces the feed and keeps `hfk` for the reports.

| Need | Today | With `ktf` |
|---|---|---|
| Bank and card transactions | Tiller | SimpleFIN Bridge at $15 a year plus tax, or free CSV downloads |
| Amazon orders | Copied by hand, then reformatted | An import step that reads the copied text, with less copying later |
| Categories | Tiller | Rules you own, plus a short list to review |
| Budget reports | `hfk` | `hfk`, unchanged |

## Who it is for

1. The maintainer's household, running beside Tiller until the two agree.
2. Family members, each with their own private folder and their own bank connections.
3. Other households, if the first two work out.

## What it will not do

- Move money, pay bills, or give financial advice.
- Store or ask for a bank or Amazon password.
- Write to a Tiller workbook.
- Get around a login check, two-factor prompt, or CAPTCHA. A person handles those.

## Documentation

- [Design brief](docs/DESIGN-BRIEF.md): the goal, principles, and limits.
- [Architecture](docs/ARCHITECTURE.md): the parts, how data moves, and the rules that protect it.
- [Roadmap](docs/ROADMAP.md): what gets built, in what order, and how each step is judged done.
- [Data sources](docs/DATA-SOURCES.md): what SimpleFIN, CSV files, Amazon, and Tiller can and cannot supply.
- [Decisions](docs/DECISIONS.md): choices made, choices proposed, and open questions.
- [Privacy](docs/PRIVACY.md): what must stay out of this repository, and who receives data.
- [Working with AI](docs/WORKING-WITH-AI.md): what an assistant may read and what agents may do.
- [Agent instructions](AGENTS.md): rules for AI assistants working in this repository.

Kitchen Table Finance is not affiliated with Tiller, SimpleFIN, or Amazon.
