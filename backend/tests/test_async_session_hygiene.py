"""Async endpoints must not hold a transaction or block the event loop.

The four `async def` endpoints (extraction, research run, reply generation,
provider evidence capture) use a synchronous SQLAlchemy session around an
awaited external call (LLM or knowledge provider). Two defects followed:

1. The first query auto-began a transaction that stayed open for the whole
   external call (up to timeout x retries): the connection sat
   "idle in transaction", pinned a pool slot and held snapshot/locks.
2. Every synchronous query ran on the event-loop thread, stalling all other
   in-flight requests for its duration.

Each test parks inside the external call and checks, from an independent
connection, that no backend is idle in transaction; a cursor-execute listener
asserts no SQL ran on the event-loop thread during the request.
"""
import os
import threading

import psycopg
import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
from app.providers.contracts import LLMResult, LLMUsage
from tests.conftest import requires_db
from tests.test_extraction_v2_schema import valid_payload

pytestmark = requires_db


def _libpq_url() -> str:
    return os.environ["DATABASE_URL"].replace("postgresql+psycopg://", "postgresql://", 1)


def _idle_in_transaction_backends() -> int:
    with psycopg.connect(_libpq_url(), autocommit=True) as conn:
        return conn.execute(
            "SELECT count(*) FROM pg_stat_activity "
            "WHERE datname = current_database() AND pid <> pg_backend_pid() "
            "AND state LIKE 'idle in transaction%'"
        ).fetchone()[0]


class Probe:
    """Records, during the external call, what the database looks like."""

    def __init__(self):
        self.loop_thread: int | None = None
        self.idle_in_tx_during_call: int | None = None
        self.sql_threads: set[int] = set()

    def during_call(self) -> None:
        self.loop_thread = threading.get_ident()
        self.idle_in_tx_during_call = _idle_in_transaction_backends()


@pytest.fixture
def probe():
    probe = Probe()

    def record(conn, cursor, statement, parameters, context, executemany):
        probe.sql_threads.add(threading.get_ident())

    event.listen(Engine, "before_cursor_execute", record)
    try:
        yield probe
    finally:
        event.remove(Engine, "before_cursor_execute", record)


def _assert_clean(probe: Probe) -> None:
    assert probe.loop_thread is not None, "external call was never reached"
    assert probe.idle_in_tx_during_call == 0, "a connection stayed idle in transaction across the external call"
    assert probe.loop_thread not in probe.sql_threads, "synchronous SQL ran on the event-loop thread"


def _create_inquiry(client) -> dict:
    return client.post(
        "/api/v1/inquiries",
        json={"subject": "RFQ", "raw_text": "Nordlicht GmbH needs 1,000 ANC earbuds for Germany.", "source_type": "TEXT"},
    ).json()


def _override_llm(client, provider) -> None:
    from app.api.dependencies import get_llm_provider

    async def dependency():
        yield provider

    client.app.dependency_overrides[get_llm_provider] = dependency


def test_extraction_releases_transaction_and_loop(client, probe):
    inquiry = _create_inquiry(client)

    class Provider:
        model_name = "fake-deepseek"

        async def generate_structured(self, **kwargs):
            probe.during_call()
            return LLMResult(
                data=StructuredInquiryExtraction.model_validate(valid_payload()),
                provider="deepseek", model=self.model_name,
                usage=LLMUsage(1, 1, 2), latency_ms=1, finish_reason="stop", raw_content="{}",
            )

    _override_llm(client, Provider())
    probe.sql_threads.clear()
    response = client.post(f'/api/v1/inquiries/{inquiry["id"]}/extract')
    assert response.status_code == 200
    assert response.json()["extraction_status"] == "SUCCESS"
    _assert_clean(probe)


def test_reply_generation_releases_transaction_and_loop(client, probe):
    inquiry = _create_inquiry(client)
    communication = client.post(f'/api/v1/inquiries/{inquiry["id"]}/communications', json={}).json()

    class Provider:
        model_name = "fake-model"

        async def generate_structured(self, *, output_schema, **kwargs):
            probe.during_call()
            return LLMResult(
                data=output_schema(subject="Re: RFQ", body="Dear Partner", key_points=["a"], unconfirmed_items=["b"]),
                provider="fake", model=self.model_name,
                usage=LLMUsage(1, 1, 2), latency_ms=1, finish_reason="stop", raw_content="{}",
            )

    _override_llm(client, Provider())
    probe.sql_threads.clear()
    response = client.post(
        f'/api/v1/communications/{communication["id"]}/generate',
        json={"language": "中文", "tone": "Formal Business"},
    )
    assert response.status_code == 200
    _assert_clean(probe)


def _parking_knowledge_provider(base, probe: Probe):
    class Parking(base):
        async def fetch(self, query):
            probe.during_call()
            return await super().fetch(query)

    return Parking


def test_research_run_releases_transaction_and_loop(client, probe, monkeypatch):
    from app.application import research_service as module

    inquiry = _create_inquiry(client)
    monkeypatch.setitem(
        module.RESEARCH_PROVIDERS, "zhihu_demo", _parking_knowledge_provider(module.DemoZhihuProvider, probe)
    )
    probe.sql_threads.clear()
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/research-runs',
        json={"query": "德国客户首次报价前需确认什么？", "provider_codes": ["zhihu_demo"]},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "SUCCESS"
    _assert_clean(probe)


def test_provider_evidence_capture_releases_transaction_and_loop(client, probe, monkeypatch):
    from app.api import evidence as module

    inquiry = _create_inquiry(client)
    monkeypatch.setitem(
        module.CAPTURE_PROVIDERS, "zhihu_demo", _parking_knowledge_provider(module.DemoZhihuProvider, probe)
    )
    probe.sql_threads.clear()
    response = client.post(
        f'/api/v1/inquiries/{inquiry["id"]}/evidence',
        json={"kind": "PROVIDER", "provider_code": "zhihu_demo", "query": "德国 蓝牙耳机 认证"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "CAPTURED"
    _assert_clean(probe)
