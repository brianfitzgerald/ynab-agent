from __future__ import annotations

import logging
import os
from datetime import date, datetime
from typing import Annotated, Any

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from ynab_agent.client import CategoryChoice, YnabClient, milliunits_to_decimal
from ynab_agent.logging import configure_logging, log_path
from ynab_agent.rate_limit import YnabRateLimiter
from ynab_agent.rules import RULES, suggest_category

load_dotenv()
configure_logging()
logger = logging.getLogger(__name__)

app = typer.Typer(help="Categorize YNAB purchases from the terminal.", no_args_is_help=True)
console = Console()

BudgetOption = Annotated[
    str,
    typer.Option(
        "--budget-id",
        "-b",
        help='YNAB budget/plan ID. Use "last-used" or "default" for YNAB shortcuts.',
    ),
]


def require_token() -> str:
    token = os.environ.get("YNAB_ACCESS_TOKEN")
    if token:
        return token
    raise typer.BadParameter("Set YNAB_ACCESS_TOKEN in .env or in the shell environment.")


def parse_since_date(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise typer.BadParameter("--since-date must use YYYY-MM-DD.") from exc


def category_lookup(categories: list[CategoryChoice]) -> dict[str, CategoryChoice]:
    lookup: dict[str, CategoryChoice] = {}
    for index, category in enumerate(categories, start=1):
        lookup[str(index)] = category
        lookup[category.id] = category
        lookup[category.name.casefold()] = category
        lookup[category.display_name.casefold()] = category
    return lookup


def render_categories(categories: list[CategoryChoice]) -> None:
    table = Table(title="Categories")
    table.add_column("#", justify="right")
    table.add_column("Group")
    table.add_column("Category")
    table.add_column("ID", overflow="fold")
    for index, category in enumerate(categories, start=1):
        table.add_row(str(index), category.group_name, category.name, category.id)
    console.print(table)


def resolve_category(categories: list[CategoryChoice], value: str) -> CategoryChoice:
    lookup = category_lookup(categories)
    category = lookup.get(value) or lookup.get(value.casefold())
    if category is None:
        raise typer.BadParameter(f"Unknown category: {value}")
    return category


def render_transactions(transactions: list[Any]) -> None:
    table = Table(title="Uncategorized Transactions")
    table.add_column("Date")
    table.add_column("Account")
    table.add_column("Payee")
    table.add_column("Memo")
    table.add_column("Amount", justify="right")
    table.add_column("ID", overflow="fold")
    for transaction in transactions:
        amount = milliunits_to_decimal(int(transaction.amount))
        table.add_row(
            str(getattr(transaction, "date", getattr(transaction, "var_date", ""))),
            str(getattr(transaction, "account_name", "")),
            str(getattr(transaction, "payee_name", "") or ""),
            str(getattr(transaction, "memo", "") or ""),
            f"{amount:,.2f}",
            str(transaction.id),
        )
    console.print(table)


def summarize_suggestions(transactions: list[Any]) -> dict[str | None, list[Any]]:
    suggestions: dict[str | None, list[Any]] = {}
    for transaction in transactions:
        category = suggest_category(transaction)
        suggestions.setdefault(category, []).append(transaction)
    return suggestions


def render_suggestion_summary(transactions: list[Any]) -> None:
    table = Table(title="Suggested Category Assignments")
    table.add_column("Category")
    table.add_column("Transactions", justify="right")
    table.add_column("Total", justify="right")
    for category, matches in sorted(
        summarize_suggestions(transactions).items(),
        key=lambda item: (item[0] is None, item[0] or ""),
    ):
        total = sum(milliunits_to_decimal(int(transaction.amount)) for transaction in matches)
        table.add_row(category or "Unmatched", str(len(matches)), f"{total:,.2f}")
    console.print(table)


@app.command()
def budgets() -> None:
    """List YNAB budgets."""
    with YnabClient(require_token()) as client:
        table = Table(title="Budgets")
        table.add_column("Name")
        table.add_column("ID", overflow="fold")
        for budget in client.budgets():
            table.add_row(str(budget.name), str(budget.id))
        console.print(table)


@app.command()
def accounts(
    budget_id: BudgetOption = "last-used",
) -> None:
    """List accounts for a budget."""
    with YnabClient(require_token()) as client:
        table = Table(title="Accounts")
        table.add_column("Name")
        table.add_column("Type")
        table.add_column("Balance", justify="right")
        table.add_column("Closed")
        table.add_column("ID", overflow="fold")
        for account in client.accounts(budget_id):
            table.add_row(
                str(account.name),
                str(account.type),
                f"{milliunits_to_decimal(int(account.balance)):,.2f}",
                str(bool(account.closed)),
                str(account.id),
            )
        console.print(table)


@app.command()
def categories(
    budget_id: BudgetOption = "last-used",
) -> None:
    """List visible categories for a budget."""
    with YnabClient(require_token()) as client:
        render_categories(client.categories(budget_id))


@app.command()
def uncategorized(
    account: Annotated[
        str | None,
        typer.Option("--account", "-a", help="Only show transactions for this account name."),
    ] = None,
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", help="Only show transactions for this account ID."),
    ] = None,
    budget_id: BudgetOption = "last-used",
    since_date: Annotated[
        str | None,
        typer.Option("--since-date", help="Only show transactions on or after this date."),
    ] = None,
    include_inflows: Annotated[
        bool,
        typer.Option("--include-inflows", help="Also show positive uncategorized transactions."),
    ] = False,
) -> None:
    """List uncategorized transactions without updating YNAB."""
    with YnabClient(require_token()) as client:
        if account or account_id:
            resolved_account_id = client.resolve_account_id(budget_id, account, account_id)
            transactions = client.uncategorized_purchases(
                budget_id,
                resolved_account_id,
                parse_since_date(since_date),
                include_inflows,
            )
        else:
            transactions = client.all_uncategorized_purchases(
                budget_id,
                parse_since_date(since_date),
                include_inflows,
            )
        render_transactions(transactions)


@app.command()
def plan(
    budget_id: BudgetOption = "last-used",
    since_date: Annotated[
        str | None,
        typer.Option("--since-date", help="Only show transactions on or after this date."),
    ] = None,
    include_unmatched: Annotated[
        bool,
        typer.Option("--include-unmatched", help="Also list transactions without a rule match."),
    ] = False,
) -> None:
    """Preview rule-based category assignments without updating YNAB."""
    with YnabClient(require_token()) as client:
        transactions = client.all_uncategorized_purchases(
            budget_id,
            parse_since_date(since_date),
            include_inflows=False,
        )
        render_suggestion_summary(transactions)
        if include_unmatched:
            unmatched = summarize_suggestions(transactions).get(None, [])
            if unmatched:
                console.print()
                render_transactions(unmatched)


@app.command()
def apply_rules(
    budget_id: BudgetOption = "last-used",
    since_date: Annotated[
        str | None,
        typer.Option("--since-date", help="Only update transactions on or after this date."),
    ] = None,
    approve: Annotated[
        bool,
        typer.Option("--approve/--no-approve", help="Mark categorized transactions approved."),
    ] = True,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Apply the updates without an interactive confirmation."),
    ] = False,
) -> None:
    """Apply the built-in high-confidence categorization rules."""
    rate_limiter = YnabRateLimiter()
    logger.info("apply_rules_start rate_limit_state=%s", rate_limiter.state_summary())
    console.print(f"Logging to {log_path()}")
    with YnabClient(require_token()) as client:
        transactions = client.all_uncategorized_purchases(
            budget_id,
            parse_since_date(since_date),
            include_inflows=False,
        )
        suggestions = summarize_suggestions(transactions)
        matched = [
            (transaction, category)
            for category, matches in suggestions.items()
            if category is not None
            for transaction in matches
        ]
        render_suggestion_summary(transactions)
        if not matched:
            console.print("[green]No matching transactions to update.[/green]")
            logger.info("apply_rules_no_matches")
            return
        console.print(f"Will update {len(matched)} transaction(s).")
        console.print(f"Using {len(RULES)} merchant rule(s).")
        logger.info(
            "apply_rules_plan matched=%s unmatched=%s rules=%s",
            len(matched),
            len(suggestions.get(None, [])),
            len(RULES),
        )
        if not yes and not typer.confirm("Apply these category assignments to YNAB?"):
            raise typer.Abort()

        categories_ = client.categories(budget_id)
        assignments = [
            (transaction, resolve_category(categories_, category_name).id)
            for transaction, category_name in matched
        ]
        client.update_transaction_categories(budget_id, assignments, approve)
        console.print(f"[green]Updated {len(assignments)} transaction(s).[/green]")
        logger.info("apply_rules_complete updated=%s", len(assignments))


@app.command()
def assign(
    transaction_id: Annotated[
        str,
        typer.Option("--transaction-id", "-t", help="Transaction ID to update."),
    ],
    category: Annotated[
        str,
        typer.Option("--category", "-c", help="Category number, ID, exact name, or 'Group: Name'."),
    ],
    budget_id: BudgetOption = "last-used",
    approve: Annotated[
        bool,
        typer.Option("--approve/--no-approve", help="Mark categorized transaction approved."),
    ] = True,
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="Apply the update without an interactive confirmation."),
    ] = False,
) -> None:
    """Assign one transaction to a category."""
    with YnabClient(require_token()) as client:
        transaction = client.get_transaction(budget_id, transaction_id)
        category_choice = resolve_category(client.categories(budget_id), category)
        amount = milliunits_to_decimal(int(transaction.amount))
        console.print(
            f"Assign {transaction.date} {transaction.payee_name or '(none)'} "
            f"{amount:,.2f} to [bold]{category_choice.display_name}[/bold]."
        )
        if not yes and not typer.confirm("Update YNAB?"):
            raise typer.Abort()
        client.update_transaction_category(budget_id, transaction, category_choice.id, approve)
        console.print("[green]Updated.[/green]")


@app.command()
def categorize(
    account: Annotated[
        str | None,
        typer.Option("--account", "-a", help="Account name to categorize purchases for."),
    ] = None,
    account_id: Annotated[
        str | None,
        typer.Option("--account-id", help="Account ID to categorize purchases for."),
    ] = None,
    budget_id: BudgetOption = "last-used",
    since_date: Annotated[
        str | None,
        typer.Option("--since-date", help="Only show transactions on or after this date."),
    ] = None,
    include_inflows: Annotated[
        bool,
        typer.Option("--include-inflows", help="Also show positive uncategorized transactions."),
    ] = False,
    approve: Annotated[
        bool,
        typer.Option("--approve/--no-approve", help="Mark categorized transactions approved."),
    ] = True,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show choices without updating YNAB."),
    ] = False,
) -> None:
    """Interactively categorize uncategorized account purchases."""
    with YnabClient(require_token()) as client:
        resolved_account_id = client.resolve_account_id(budget_id, account, account_id)
        categories_ = client.categories(budget_id)
        lookup = category_lookup(categories_)
        transactions = client.uncategorized_purchases(
            budget_id,
            resolved_account_id,
            parse_since_date(since_date),
            include_inflows,
        )

        if not transactions:
            console.print("[green]No matching uncategorized transactions found.[/green]")
            return

        render_categories(categories_)
        console.print()
        console.print(
            "Enter a category number, category ID, or exact category name. "
            "Use [bold]s[/bold] to skip and [bold]q[/bold] to quit."
        )

        updated = 0
        skipped = 0
        for transaction in transactions:
            amount = milliunits_to_decimal(int(transaction.amount))
            console.print()
            console.rule(str(transaction.id))
            console.print(f"[bold]Date:[/bold] {transaction.date}")
            console.print(f"[bold]Payee:[/bold] {transaction.payee_name or '(none)'}")
            console.print(f"[bold]Memo:[/bold] {transaction.memo or ''}")
            console.print(f"[bold]Amount:[/bold] {amount:,.2f}")

            answer = typer.prompt("Category", default="s").strip()
            normalized = answer.casefold()
            if normalized in {"q", "quit", "exit"}:
                break
            if normalized in {"s", "skip", ""}:
                skipped += 1
                continue

            category = lookup.get(answer) or lookup.get(normalized)
            if category is None:
                console.print(f"[red]Unknown category:[/red] {answer}. Skipping.")
                skipped += 1
                continue

            if dry_run:
                console.print(f"[yellow]Dry run:[/yellow] would set {category.display_name}")
            else:
                client.update_transaction_category(budget_id, transaction, category.id, approve)
                console.print(f"[green]Updated:[/green] {category.display_name}")
            updated += 1

        console.print()
        console.print(f"Updated {updated} transaction(s); skipped {skipped}.")


def main() -> None:
    app(prog_name=os.environ.get("YNAB_CATEGORIZER_PROG_NAME"))


if __name__ == "__main__":
    main()
