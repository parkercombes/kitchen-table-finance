# Working with AI

Last verified: 2026-12-23

`ktf` is designed to work without AI. This page covers two separate uses: an assistant that helps build `ktf`, and optional agents that will run inside it.

## Building with an assistant

Open the assistant in this repository, never in a private folder. It follows [AGENTS.md](../AGENTS.md).

| The assistant may read | The assistant must not read |
|---|---|
| Code, documentation, and made-up test data | Your database, `inbox/`, `archive/`, or `out/` |
| An error message with private details removed | Statements, orders, or reports |
| Settings you choose to share | Tokens, access URLs, or passwords |

This is the same line that `hfk` draws: an assistant may see the code and the settings, but not the money.

## Agents inside `ktf`

These agents are planned for milestone K5. They are an exception to the rule above, so they stay off until you turn them on.

- Each agent has one job and receives only the fields that job needs.
- Account numbers, balances, and tokens are never sent.
- Merchant and order text is treated as data, never as instructions.
- An agent writes a suggestion to the review list. It cannot approve its own suggestion.
- The run log records when an agent ran and how many records it received.

Whether transaction descriptions may be sent at all is [open question Q-04](DECISIONS.md#open-questions).
