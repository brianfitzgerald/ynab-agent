from decimal import Decimal

from ynab_agent.cli import category_lookup
from ynab_agent.client import CategoryChoice, milliunits_to_decimal


def test_milliunits_to_decimal() -> None:
    assert milliunits_to_decimal(-12345) == Decimal("-12.345")


def test_category_lookup_accepts_index_id_and_names() -> None:
    category = CategoryChoice(id="cat-1", group_name="Everyday", name="Groceries")

    lookup = category_lookup([category])

    assert lookup["1"] == category
    assert lookup["cat-1"] == category
    assert lookup["groceries"] == category
    assert lookup["everyday: groceries"] == category

