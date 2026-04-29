from __future__ import annotations

import os
from datetime import date, datetime
from typing import Annotated

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from ynab_agent.client import CategoryChoice, YnabClient, milliunits_to_decimal

load_dotenv()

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
TokenOption = Annotated[
    str | None,
    typer.Option(
        "--token",
        envvar="YNAB_ACCESS_TOKEN",
        help="YNAB API access token. Defaults to YNAB_ACCESS_TOKEN.",
    ),
]


def require_token(token: str | None) -> str:
    if token:
        return token
    raise typer.BadParameter("Set YNAB_ACCESS_TOKEN or pass --token.")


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


@app.command()
def budgets(token: TokenOption = None) -> None:
    """List YNAB budgets."""
    with YnabClient(require_token(token)) as client:
        table = Table(title="Budgets")
        table.add_column("Name")
        table.add_column("ID", overflow="fold")
        for budget in client.budgets():
            table.add_row(budget.name, budget.id)
        console.print(table)


@app.command()
def accounts(
    budget_id: BudgetOption = "last-used",
    token: TokenOption = None,
) -> None:
    """List accounts for a budget."""
    with YnabClient(require_token(token)) as client:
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
    token: TokenOption = None,
) -> None:
    """List visible categories for a budget."""
    with YnabClient(require_token(token)) as client:
        render_categories(client.categories(budget_id))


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
    token: TokenOption = None,
) -> None:
    """Interactively categorize uncategorized account purchases."""
    with YnabClient(require_token(token)) as client:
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
