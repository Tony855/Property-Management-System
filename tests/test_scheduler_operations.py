from datetime import date, datetime, timezone
from types import SimpleNamespace

from scripts import run_scheduled_jobs as scheduler


class FakeScalar:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeRows:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return FakeScalars(self.values)


class FakeConnection:
    def __init__(self, locked=True):
        self.locked = locked

    def execute(self, statement, params=None):
        if "pg_try_advisory_lock" in str(statement):
            return FakeScalar(self.locked)
        return FakeScalar(True)


class FakePlatformSession:
    def __init__(self, tenants, locked=True):
        self.tenants = tenants
        self.conn = FakeConnection(locked)
        self.commits = 0
        self.rollbacks = 0
        self.closed = False

    def connection(self):
        return self.conn

    def execute(self, statement):
        return FakeRows(self.tenants)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


def test_daily_scheduler_runs_platform_and_each_tenant(monkeypatch):
    tenants = [
        SimpleNamespace(id="tenant-a", database_name="db_a", database_role="role_a"),
        SimpleNamespace(id="tenant-b", database_name="db_b", database_role="role_b"),
    ]
    platform_db = FakePlatformSession(tenants)
    monkeypatch.setattr(scheduler, "platform_session", lambda: platform_db)
    monkeypatch.setattr(
        scheduler, "run_subscription_lifecycle",
        lambda db, now, actor_id: {"evaluated": 3, "changed": []},
    )
    outcomes = iter([2, 0])

    def run_tenant(tenant, database_template, master_key, as_of):
        assert database_template == "postgresql://template"
        assert master_key == "a" * 64
        assert as_of == date(2026, 12, 26)
        return next(outcomes)

    monkeypatch.setattr(scheduler, "_run_tenant_broadband_expiry", run_tenant)
    monkeypatch.setenv("DATABASE_URL", "postgresql://template")
    monkeypatch.setenv("EPMS_TENANT_SECRET_KEY", "a" * 64)

    result = scheduler.run_daily_jobs(datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc))

    assert result["platform"]["evaluated"] == 3
    assert [row["expired_broadband_subscriptions"] for row in result["tenants"]] == [2, 0]
    assert result["errors"] == []
    assert platform_db.commits == 1
    assert platform_db.closed is True


def test_daily_scheduler_skips_when_advisory_lock_is_held(monkeypatch):
    platform_db = FakePlatformSession([], locked=False)
    monkeypatch.setattr(scheduler, "platform_session", lambda: platform_db)
    monkeypatch.setattr(
        scheduler, "run_subscription_lifecycle",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not run")),
    )

    result = scheduler.run_daily_jobs(datetime(2026, 12, 26, tzinfo=timezone.utc))

    assert "skipped" in result
    assert platform_db.closed is True
    assert platform_db.commits == 0


def test_one_tenant_failure_does_not_stop_later_tenants(monkeypatch):
    tenants = [
        SimpleNamespace(id="tenant-fail", database_name="db_fail", database_role="role_fail"),
        SimpleNamespace(id="tenant-ok", database_name="db_ok", database_role="role_ok"),
    ]
    platform_db = FakePlatformSession(tenants)
    monkeypatch.setattr(scheduler, "platform_session", lambda: platform_db)
    monkeypatch.setattr(
        scheduler, "run_subscription_lifecycle",
        lambda db, now, actor_id: {"evaluated": 0, "changed": []},
    )

    def run_tenant(tenant, database_template, master_key, as_of):
        if tenant.id == "tenant-fail":
            raise RuntimeError("connection failure")
        return 1

    monkeypatch.setattr(scheduler, "_run_tenant_broadband_expiry", run_tenant)
    monkeypatch.setenv("DATABASE_URL", "postgresql://template")
    monkeypatch.setenv("EPMS_TENANT_SECRET_KEY", "b" * 64)

    result = scheduler.run_daily_jobs(datetime(2026, 12, 26, tzinfo=timezone.utc))

    assert [row["status"] for row in result["tenants"]] == ["failed", "success"]
    assert len(result["errors"]) == 1
    assert result["errors"][0]["tenant_id"] == "tenant-fail"
    assert platform_db.closed is True
