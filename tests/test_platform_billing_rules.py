from decimal import Decimal

import pytest

from app.platform_billing import SUBSCRIPTION_TRANSITIONS, money


def test_subscription_state_machine_allows_only_declared_transitions():
    assert "GRACE_PERIOD" in SUBSCRIPTION_TRANSITIONS["PAST_DUE"]
    assert "SUSPENDED" in SUBSCRIPTION_TRANSITIONS["GRACE_PERIOD"]
    assert SUBSCRIPTION_TRANSITIONS["CANCELLED"] == set()


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "not-money"])
def test_platform_billing_rejects_non_positive_or_invalid_money(value):
    with pytest.raises(ValueError):
        money(value)


def test_platform_billing_normalizes_money_to_cents():
    assert money("29") == Decimal("29.00")
    assert money("29.129") == Decimal("29.13")


def test_subscription_transition_graph_has_no_reactivation_from_cancelled():
    assert "ACTIVE" not in SUBSCRIPTION_TRANSITIONS["CANCELLED"]
