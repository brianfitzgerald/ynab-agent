# Repository Guidelines

## Project Structure & Module Organization

This repository is a Python CLI project for categorizing YNAB transactions.
Source code lives in `src/ynab_agent/`:

- `cli.py` defines Typer commands such as `budgets`, `plan`, and `apply-rules`.
- `client.py` wraps the generated YNAB SDK.
- `rules.py` contains merchant-to-category matching rules.
- `rate_limit.py` and `logging.py` handle API safety and diagnostics.

Tests live in `tests/` and should mirror the behavior of the modules they cover.
Project metadata and tool config are in `pyproject.toml`; dependency locking is in `uv.lock`.

## Build, Test, and Development Commands

- `uv sync`: create/update the virtual environment and install dependencies.
- `uv run ynab-categorizer --help`: inspect available CLI commands.
- `uv run ynab-categorizer plan --include-unmatched`: preview rule matches without writing to YNAB.
- `uv run ynab-categorizer apply-rules --yes`: apply matched rules with the bulk update path.
- `uv run ruff check .`: run lint checks.
- `uv run ty check .`: run static type checks.
- `uv run pytest`: run the test suite.

## Coding Style & Naming Conventions

Use Python 3.12+ syntax, 4-space indentation, and explicit type annotations for new public helpers.
Keep modules small and purpose-specific. Use `snake_case` for functions, variables, and module names;
use `PascalCase` for dataclasses and classes. Ruff enforces import order and lint rules configured in
`pyproject.toml`.

## Testing Guidelines

Tests use `pytest`. Name test files `test_*.py` and test functions `test_*`.
Prefer focused unit tests for rule matching, rate-limit behavior, and formatting helpers. Avoid tests
that call the live YNAB API; use local objects or temporary files instead.

## Commit & Pull Request Guidelines

The repository has minimal history, so use concise imperative commit messages, for example:
`Add bulk YNAB rate limiter`. Pull requests should include a short description, commands run, and any
YNAB behavior changed. Include before/after CLI output when changing categorization or display logic.

## Security & Configuration Tips

YNAB credentials are loaded from `.env` via `YNAB_ACCESS_TOKEN`. Never commit `.env`, access tokens,
logs containing sensitive financial details, or cache files. The client respects YNAB’s 200 requests/hour
limit using `~/.cache/ynab-agent/rate-limit.json`; do not bypass `YnabClient._request`.
