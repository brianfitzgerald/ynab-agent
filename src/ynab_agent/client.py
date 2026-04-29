from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Protocol, TypeVar, cast
from uuid import UUID

import ynab
from ynab.exceptions import ApiException

from ynab_agent.rate_limit import YnabRateLimiter

T = TypeVar("T")
logger = logging.getLogger(__name__)


class YnabObject(Protocol):
    id: str
    name: str


@dataclass(frozen=True)
class CategoryChoice:
    id: str
    name: str
    group_name: str

    @property
    def display_name(self) -> str:
        return f"{self.group_name}: {self.name}"


class YnabClient:
    def __init__(self, access_token: str, rate_limiter: YnabRateLimiter | None = None) -> None:
        configuration = ynab.Configuration(access_token=access_token)
        self._api_client = ynab.ApiClient(configuration)
        self._plans_api = ynab.PlansApi(self._api_client)
        self._accounts_api = ynab.AccountsApi(self._api_client)
        self._categories_api = ynab.CategoriesApi(self._api_client)
        self._transactions_api = ynab.TransactionsApi(self._api_client)
        self._rate_limiter = rate_limiter or YnabRateLimiter()
        self._request_timeout = 30.0

    def close(self) -> None:
        api_client = cast(Any, self._api_client)
        api_client.__exit__(None, None, None)

    def __enter__(self) -> YnabClient:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def budgets(self) -> list[YnabObject]:
        response = self._request(lambda: self._plans_api.get_plans(_request_timeout=30.0))
        return list(cast(Iterable[YnabObject], response.data.plans))

    def accounts(self, budget_id: str) -> list[Any]:
        response = self._request(
            lambda: self._accounts_api.get_accounts(
                budget_id,
                _request_timeout=self._request_timeout,
            )
        )
        return list(response.data.accounts)

    def get_transaction(self, budget_id: str, transaction_id: str) -> Any:
        response = self._request(
            lambda: self._transactions_api.get_transaction_by_id(
                budget_id,
                transaction_id,
                _request_timeout=self._request_timeout,
            )
        )
        return response.data.transaction

    def resolve_account_id(
        self,
        budget_id: str,
        account: str | None,
        account_id: str | None,
    ) -> str:
        if account_id:
            return account_id
        if not account:
            msg = "Provide either --account or --account-id."
            raise ValueError(msg)

        matches = [
            candidate
            for candidate in self.accounts(budget_id)
            if candidate.name.casefold() == account.casefold()
        ]
        if len(matches) == 1:
            return str(matches[0].id)
        if len(matches) > 1:
            names = ", ".join(str(match.id) for match in matches)
            msg = f"Multiple accounts named {account!r}; pass --account-id. Matches: {names}"
            raise ValueError(msg)

        available = ", ".join(str(candidate.name) for candidate in self.accounts(budget_id))
        msg = f"Account {account!r} not found. Available accounts: {available}"
        raise ValueError(msg)

    def categories(self, budget_id: str) -> list[CategoryChoice]:
        response = self._request(
            lambda: self._categories_api.get_categories(
                budget_id,
                _request_timeout=self._request_timeout,
            )
        )
        choices: list[CategoryChoice] = []
        for group in response.data.category_groups:
            if getattr(group, "deleted", False) or getattr(group, "hidden", False):
                continue
            for category in group.categories:
                if getattr(category, "deleted", False) or getattr(category, "hidden", False):
                    continue
                choices.append(
                    CategoryChoice(
                        id=str(category.id),
                        name=str(category.name),
                        group_name=str(group.name),
                    )
                )
        return choices

    def uncategorized_purchases(
        self,
        budget_id: str,
        account_id: str,
        since_date: date | None,
        include_inflows: bool,
    ) -> list[Any]:
        response = self._request(
            lambda: self._transactions_api.get_transactions_by_account(
                budget_id,
                account_id,
                since_date=since_date,
                type="uncategorized",
                _request_timeout=self._request_timeout,
            )
        )
        transactions = list(response.data.transactions)
        if include_inflows:
            return transactions
        return [transaction for transaction in transactions if int(transaction.amount) < 0]

    def all_uncategorized_purchases(
        self,
        budget_id: str,
        since_date: date | None,
        include_inflows: bool,
    ) -> list[Any]:
        response = self._request(
            lambda: self._transactions_api.get_transactions(
                budget_id,
                since_date=since_date,
                type="uncategorized",
                _request_timeout=self._request_timeout,
            )
        )
        transactions = list(response.data.transactions)
        if include_inflows:
            return transactions
        return [transaction for transaction in transactions if int(transaction.amount) < 0]

    def update_transaction_category(
        self,
        budget_id: str,
        transaction: Any,
        category_id: str,
        approve: bool,
    ) -> Any:
        existing_transaction = ynab.ExistingTransaction(
            account_id=transaction.account_id,
            date=getattr(transaction, "date", transaction.var_date),
            amount=transaction.amount,
            payee_id=getattr(transaction, "payee_id", None),
            payee_name=getattr(transaction, "payee_name", None),
            category_id=UUID(category_id),
            memo=getattr(transaction, "memo", None),
            cleared=getattr(transaction, "cleared", None),
            approved=approve or bool(getattr(transaction, "approved", False)),
            flag_color=getattr(transaction, "flag_color", None),
        )
        wrapper = ynab.PutTransactionWrapper(transaction=existing_transaction)
        return self._request(
            lambda: self._transactions_api.update_transaction(
                budget_id,
                transaction.id,
                wrapper,
                _request_timeout=self._request_timeout,
            )
        )

    def update_transaction_categories(
        self,
        budget_id: str,
        assignments: list[tuple[Any, str]],
        approve: bool,
    ) -> Any:
        transactions = [
            ynab.SaveTransactionWithIdOrImportId(
                id=str(transaction.id),
                category_id=UUID(category_id),
                approved=approve or bool(getattr(transaction, "approved", False)),
            )
            for transaction, category_id in assignments
        ]
        wrapper = ynab.PatchTransactionsWrapper(transactions=transactions)
        logger.info("ynab_bulk_update_transaction_categories count=%s", len(transactions))
        return self._request(
            lambda: self._transactions_api.update_transactions(
                budget_id,
                wrapper,
                _request_timeout=self._request_timeout,
            )
        )

    def _request(self, call: Callable[[], T]) -> T:
        for attempt in range(2):
            try:
                return self._rate_limiter.run(call)
            except ApiException as exc:
                if getattr(exc, "status", None) != 429 or attempt == 1:
                    logger.exception(
                        "ynab_request_failed status=%s attempt=%s",
                        getattr(exc, "status", None),
                        attempt + 1,
                    )
                    raise
                logger.warning("ynab_request_429 attempt=%s", attempt + 1)
                self._rate_limiter.wait_after_429()
        msg = "Failed to complete YNAB request after rate-limit retry."
        raise RuntimeError(msg)


def milliunits_to_decimal(amount: int) -> Decimal:
    return Decimal(amount) / Decimal(1000)
