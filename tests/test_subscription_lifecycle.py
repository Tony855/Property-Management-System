from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from app.platform_billing import next_lifecycle_status


NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def sub(status, **kwargs):
    values = {
        "status": status,
        "current_period_end": date(2026, 12, 24),
        "grace_days": 7,
        "grace_started_at": None,
    }
    values.update(kwargs)
    return SimpleNamespace(**values)


def test_trial_expiry_enters_past_due():
    assert next_lifecycle_status(sub("TRIAL"), None, NOW) == "PAST_DUE"


def test_active_subscription_with_overdue_invoice_enters_past_due():
    invoice = SimpleNamespace(due_date=date(2026, 12, 20))
    assert next_lifecycle_status(sub("ACTIVE"), invoice, NOW) == "PAST_DUE"


def test_past_due_enters_grace_period_once():
    assert next_lifecycle_status(sub("PAST_DUE"), None, NOW) == "GRACE_PERIOD"


def test_grace_period_suspends_only_after_grace_days():
    started = NOW - timedelta(days=8)
    assert next_lifecycle_status(sub("GRACE_PERIOD", grace_started_at=started), None, NOW) == "SUSPENDED"
    assert next_lifecycle_status(sub("GRACE_PERIOD", grace_started_at=NOW), None, NOW) is None


def test_paid_active_subscription_does_not_transition():
    active = sub("ACTIVE", current_period_end=date(2027, 1, 31))
    assert next_lifecycle_status(active, None, NOW) is None
