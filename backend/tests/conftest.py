"""Shared test fixtures and the database-availability gate.

Two modes, selected by the `REQUIRE_TEST_DB` environment variable:

- Default (local convenience): if PostgreSQL is unreachable, database-backed
  tests are skipped so the non-DB suite still runs.
- Strict (`REQUIRE_TEST_DB=1`, used by CI): an unreachable or unmigrated
  database is a hard error. The run fails instead of reporting success with
  silently skipped tests.

The strict mode exists because a skip-on-missing-database default makes the
suite green-when-broken: without it, a CI job lacking PostgreSQL reports
success while every persistence, revision/409, import and extraction-API
guarantee goes unverified.
"""
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://exporbit:exporbit_dev@localhost:5432/exporbit_test")

from app.infrastructure.database import get_session  # noqa: E402
from app.main import app  # noqa: E402

engine = create_engine(os.environ["DATABASE_URL"], connect_args={"connect_timeout": 3})
TestingSession = sessionmaker(bind=engine, expire_on_commit=False)

_TRUTHY = {"1", "true", "yes", "on"}

# Tables the migration chain must have created before the database-backed
# suite can be trusted. Keep this in step with migrations/versions: a test in
# tests/test_database_gate.py asserts it equals what the migrations create.
REQUIRED_TABLES = (
    "customers",
    "inquiries",
    "llm_runs",
    "source_providers",
    "evidence",
    "insights",
    "insight_evidence",
    "inquiry_extractions",
    "inquiry_files",
    "products",
    "inquiry_product_matches",
    "communications",
    "communication_versions",
    "audit_logs",
    "customer_profiles",
    "customer_risk_signals",
    "business_questions",
    "research_runs",
    "discovery_candidates",
    "business_actions",
)

# Truncation order: children before parents. `audit_logs` references inquiries
# with SET NULL, so it must be cleared too, but CASCADE handles the ordering.
_TRUNCATE_TABLES = ", ".join(REQUIRED_TABLES)


def require_database() -> bool:
    """True when a reachable, migrated test database is mandatory."""
    return os.environ.get("REQUIRE_TEST_DB", "").strip().lower() in _TRUTHY


def missing_tables(existing: set[str] | frozenset[str]) -> list[str]:
    """Required tables absent from `existing`, in migration-chain order."""
    return [name for name in REQUIRED_TABLES if name not in existing]


def _probe_database() -> tuple[bool, str | None]:
    """Return (available, reason_unavailable). Never raises."""
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception as exc:
        return False, f"cannot connect: {type(exc).__name__}: {exc}"
    try:
        existing = set(inspect(engine).get_table_names())
    except Exception as exc:
        return False, f"cannot inspect schema: {type(exc).__name__}: {exc}"
    missing = missing_tables(existing)
    if missing:
        return False, f"migrations not applied; missing tables: {', '.join(missing)}"
    return True, None


# Probe once per session. The previous implementation re-connected on every
# test through the autouse fixture.
_DB_AVAILABLE, _DB_UNAVAILABLE_REASON = _probe_database()

if require_database() and not _DB_AVAILABLE:
    raise pytest.UsageError(
        "REQUIRE_TEST_DB is set, but the PostgreSQL test database is not usable.\n"
        f"  DATABASE_URL: {os.environ['DATABASE_URL']}\n"
        f"  Reason: {_DB_UNAVAILABLE_REASON}\n"
        "Start the database and apply migrations, for example:\n"
        "  docker compose up -d postgres\n"
        "  cd backend && DATABASE_URL=<test-url> alembic upgrade head\n"
        "Unset REQUIRE_TEST_DB to run only the tests that need no database."
    )


def database_available() -> bool:
    """Session-cached availability of the migrated test database."""
    return _DB_AVAILABLE


def database_unavailable_reason() -> str | None:
    return _DB_UNAVAILABLE_REASON


# In strict mode this marker is a no-op: database-backed tests must run, and a
# failure must surface as a failure rather than a skip.
requires_db = pytest.mark.skipif(
    not _DB_AVAILABLE and not require_database(),
    reason=f"PostgreSQL test database is unavailable ({_DB_UNAVAILABLE_REASON})",
)


def pytest_report_header() -> list[str]:
    mode = "strict (REQUIRE_TEST_DB)" if require_database() else "lenient (skip if absent)"
    if _DB_AVAILABLE:
        return [f"test database: available, migrated | mode: {mode}"]
    return [f"test database: UNAVAILABLE ({_DB_UNAVAILABLE_REASON}) | mode: {mode}"]


def pytest_terminal_summary(terminalreporter) -> None:
    """Make skipped database coverage visible instead of quietly green."""
    if _DB_AVAILABLE or require_database():
        return
    skipped = len(terminalreporter.stats.get("skipped", []))
    if not skipped:
        return
    terminalreporter.write_sep("=", "database coverage not verified", yellow=True)
    terminalreporter.write_line(
        f"{skipped} test(s) were skipped because the PostgreSQL test database is unavailable."
    )
    terminalreporter.write_line(f"Reason: {_DB_UNAVAILABLE_REASON}")
    terminalreporter.write_line(
        "This run does NOT verify persistence, revision/409, import or extraction-API behaviour."
    )
    terminalreporter.write_line("Run with REQUIRE_TEST_DB=1 and a migrated database to verify them.")


def _truncate(connection) -> None:
    statement = text(f"TRUNCATE {_TRUNCATE_TABLES} RESTART IDENTITY CASCADE")
    if require_database():
        # Schema completeness was already asserted; a failure here is a real
        # defect and must not be swallowed.
        connection.execute(statement)
        return
    try:
        connection.execute(statement)
    except Exception:
        # Older migration states may not have every table yet.
        connection.execute(text("TRUNCATE inquiries, customers RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def clean_database():
    if not _DB_AVAILABLE:
        yield
        return
    with engine.begin() as connection:
        _truncate(connection)
    yield


@pytest.fixture
def client():
    def override_session():
        with TestingSession() as session:
            yield session
    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
