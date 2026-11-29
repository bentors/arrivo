import pytest

from orders.services import derive_stage

CASES = [
    (["order.created"], "placed"),
    (["order.paid"], "paid"),
    (["order.shipped", "order.paid"], "shipped"),
    (["order.delivered", "order.shipped"], "delivered"),
    (["order.paid", "order.canceled"], "canceled"),
    (["order.canceled", "order.paid"], "canceled"),
    (["order.delivered", "order.canceled"], "canceled"),
]


@pytest.mark.parametrize(("types", "expected"), CASES)
def test_derive_stage(types: list[str], expected: str) -> None:
    assert derive_stage(types) == expected
