# Working with AI

Last verified: 2026-12-24

`ktf` is designed to work without AI. This page covers two separate uses: an assistant that helps build `ktf`, and optional agents that will run inside it.

## Building with an assistant

Open the assistant in this repository, never in a private folder. It follows [AGENTS.md](../AGENTS.md).

| The assistant may read | The assistant must not read |
|---|---|
| Code, documentation, and made-up test data | Your spreadsheet, database, edit log, `inbox/`, `backups/`, `archive/`, or `out/` |
| An error message with private details removed | Statements, orders, or reports |
| Settings you choose to share | Tokens, access URLs, or passwords |

In short, an assistant may see the code and the settings, but not the money.

### How a task is handed over

The maintainer approves what "done" means, then hands over a whole milestone instead of steering each step. The [roadmap](ROADMAP.md#k0-foundations) shows which parts are set up.

1. The assistant writes a small set of acceptance tests, using made-up data. For example, two made-up bank files must produce one exact budget.
2. The maintainer reads and approves the tests before any feature code is written.
3. The assistant builds the milestone and runs the checks as it goes.
4. A separate agent, which did not write the code, reviews the change.
5. The assistant opens one pull request with the test results, screenshots, decisions made, and known risks.
6. The maintainer decides whether to merge.

Until a milestone is built, `tests/acceptance/pending.txt` lists it, and its tests are expected to fail. Starting the milestone means removing that line. The rule that blocks editing a milestone's tests is added when the maintainer approves them.

### What keeps it safe

| Safeguard | Purpose |
|---|---|
| One check command, `scripts/check.sh` | Runs the tests, privacy scan, and documentation check |
| A hook that runs the check command | Sends a cloud session back to work if a check fails, up to three times |
| The same checks on every pull request | Catches problems no matter how the change was made |
| Protection on `main` | Requires a pull request and passing checks before a merge |
| Deny rules | Block opening private files, discarding uncommitted work, merging, and editing approved tests |
| A sandbox on the maintainer's computer | Stops commands from opening `~/KitchenTableFinance`, and limits where they can write |

Deny rules match the text of a command, so they can miss an unusual way of doing the same thing. The other safeguards cover that gap.

The blocked actions are listed in `.claude/settings.json`. The hook is `.claude/hooks/check_before_stop.py`, and it runs only in cloud sessions.

### What the sandbox covers

The sandbox applies to the commands that a coding session runs. A deny rule keeps the session's file-reading tools out of the same folder.

- Keep real data only in `~/KitchenTableFinance`. The sandbox blocks that folder by its location, and any folder with that name. A private file saved anywhere else is not blocked.
- The Git and GitHub commands listed under `excludedCommands` run outside the sandbox, because they may not work inside it.
- Two tests cannot pass inside the sandbox. One opens a local web page, and the other creates a made-up `.env.local` file. The checks on the pull request run both. You can also run `scripts/check.sh` in your own terminal.
- After a change to the sandbox settings, put a dummy file in the folder and confirm that a command in a coding session cannot read it.

### Where work runs

Cloud sessions use made-up data only. Real bank files stay on the household's own computer, and the person runs `ktf` on them without an assistant reading the results.

## Agents inside `ktf`

These agents are planned for milestone K5. They are an exception to the rule above, so they stay off until you turn them on.

- Each agent has one job and receives only the fields that job needs.
- Account numbers, balances, and tokens are never sent.
- Merchant and order text is treated as data, never as instructions.
- An agent writes a suggestion to the review list. It cannot approve its own suggestion.
- The run log records when an agent ran and how many records it received.

Whether transaction descriptions may be sent at all is [open question Q-04](DECISIONS.md#open-questions).
