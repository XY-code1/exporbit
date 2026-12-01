"""Tests for the database-availability gate in conftest.

These guard A1's actual purpose: the suite must not report success while
database-backed coverage is silently skipped. They need no database.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tests import conftest as gate

BACKEND_DIR = Path(__file__).resolve().parents[1]
UNREACHABLE_URL = "postgresql+psycopg://exporbit:exporbit@127.0.0.1:1/exporbit_absent"


@pytest.mark.parametrize("value", ["1", "true", "TRUE", "yes", "on"])
def test_require_database_accepts_truthy_values(value, monkeypatch):
    monkeypatch.setenv("REQUIRE_TEST_DB", value)
    assert gate.require_database() is True


@pytest.mark.parametrize("value", ["", "0", "false", "no", "off", "  "])
def test_require_database_rejects_other_values(value, monkeypatch):
    monkeypatch.setenv("REQUIRE_TEST_DB", value)
    assert gate.require_database() is False


def test_require_database_defaults_to_lenient(monkeypatch):
    monkeypatch.delenv("REQUIRE_TEST_DB", raising=False)
    assert gate.require_database() is False


def test_required_tables_cover_the_full_migration_chain():
    # 必须覆盖迁移链创建的每一张表，否则半迁移的库可能通过严格闸门。
    assert set(gate.REQUIRED_TABLES) == {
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
    }


def test_required_tables_match_the_migration_files():
    """REQUIRED_TABLES must not drift from what the migrations actually create."""
    created = set()
    for path in (BACKEND_DIR / "migrations" / "versions").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        for match in re.finditer(r'op\.create_table\(\s*"([^"]+)"', source):
            created.add(match.group(1))
    assert created, "no created tables were parsed from the migration files"
    assert set(gate.REQUIRED_TABLES) == created, (
        f"REQUIRED_TABLES drifted from migrations.\n"
        f"  only in REQUIRED_TABLES: {sorted(set(gate.REQUIRED_TABLES) - created)}\n"
        f"  only in migrations: {sorted(created - set(gate.REQUIRED_TABLES))}"
    )


def test_a_partially_migrated_database_is_rejected():
    # An empty or half-migrated schema must not satisfy the strict gate.
    assert gate.missing_tables(set()) == list(gate.REQUIRED_TABLES)
    assert gate.missing_tables({"inquiries", "customers"}) and "llm_runs" in gate.missing_tables(
        {"inquiries", "customers"}
    )
    assert gate.missing_tables(set(gate.REQUIRED_TABLES)) == []


def _run_pytest(*, require_db: bool, database_url: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "DATABASE_URL": database_url,
        "PYTHONIOENCODING": "utf-8",
        # Keep the child from recursing into this module.
        "EXPORBIT_GATE_CHILD": "1",
    }
    if require_db:
        env["REQUIRE_TEST_DB"] = "1"
    else:
        env.pop("REQUIRE_TEST_DB", None)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
         "tests/test_inquiries.py", "--co"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )


@pytest.mark.skipif(os.environ.get("EXPORBIT_GATE_CHILD") == "1", reason="child process guard")
def test_strict_mode_fails_when_database_is_unreachable():
    result = _run_pytest(require_db=True, database_url=UNREACHABLE_URL)
    assert result.returncode != 0, "strict mode must fail, not report success"
    combined = result.stdout + result.stderr
    assert "REQUIRE_TEST_DB is set" in combined
    assert "not usable" in combined


@pytest.mark.skipif(os.environ.get("EXPORBIT_GATE_CHILD") == "1", reason="child process guard")
def test_lenient_mode_still_collects_without_a_database():
    result = _run_pytest(require_db=False, database_url=UNREACHABLE_URL)
    # Collection succeeds; the tests themselves skip at run time.
    assert result.returncode == 0, result.stdout + result.stderr
