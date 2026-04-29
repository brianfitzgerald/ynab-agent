# ynab-agent

Interactive CLI for categorizing uncategorized purchases in a specific YNAB account.

## Setup

```bash
uv sync
export YNAB_ACCESS_TOKEN="your-token"
```

YNAB personal access tokens are created from the YNAB web app account settings.

## Usage

List budgets:

```bash
uv run ynab-categorizer budgets
```

List accounts in the default or last-used budget:

```bash
uv run ynab-categorizer accounts --budget-id last-used
```

List categories:

```bash
uv run ynab-categorizer categories --budget-id last-used
```

Categorize uncategorized purchases for one account:

```bash
uv run ynab-categorizer categorize --account "Checking"
```

You can pass an account ID instead of a name:

```bash
uv run ynab-categorizer categorize --account-id "ACCOUNT_UUID"
```

Use `--since-date YYYY-MM-DD` to limit the transactions shown. The command only shows
uncategorized outflows by default.

## Checks

```bash
uv run ruff check .
uv run ty check .
uv run pytest
```

