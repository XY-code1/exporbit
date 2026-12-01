"""Concurrency guarantees for revision-guarded writes.

The rest of the suite is strictly sequential, which is why these two defects
went unnoticed:

1. `If-Match` only compared revisions in Python. Two requests holding the same
   revision both passed the check and both committed; one edit was silently
   lost. `optimistic_revision` now makes `revision` a mapper `version_id_col`,
   so the UPDATE itself carries `WHERE revision = <loaded>`.
2. AI extraction merged into the inquiry copy it read *before* the LLM call. A
   human edit committed during the call was overwritten by the AI value and its
   origin flipped back to AI. Extraction now re-reads under a row lock.
"""
import asyncio
import threading
from uuid import UUID

import pytest
from sqlalchemy.orm.exc import StaleDataError

from app.application.inquiry_extraction_service import InquiryExtractionService
from app.application.inquiry_service import InquiryService
from app.core.errors import AppError
from app.domains.extraction.v2_schemas import StructuredInquiryExtraction
from app.domains.inquiry.models import Inquiry
from app.domains.inquiry.schemas import InquiryCreate, InquiryUpdate
from app.infrastructure.database import Base
from app.providers.contracts import LLMResult, LLMUsage
from tests.conftest import TestingSession, requires_db
from tests.test_extraction_v2_schema import valid_payload

pytestmark = requires_db


def _create_inquiry() -> UUID:
    with TestingSession() as session:
        created = InquiryService(session).create(
            InquiryCreate(subject="Concurrency", raw_text="Nordlicht GmbH needs 1,000 ANC earbuds for Germany.")
        )
    return UUID(str(created.id))


def test_every_revisioned_model_uses_optimistic_locking():
    """A model with a `revision` column but no version_id_col reintroduces bug 1."""
    unguarded = [
        mapper.class_.__name__
        for mapper in Base.registry.mappers
        if "revision" in mapper.columns and mapper.version_id_col is None
    ]
    assert unguarded == []


def test_stale_orm_write_is_rejected_by_the_database(client):
    inquiry_id = _create_inquiry()
    with TestingSession() as stale, TestingSession() as fresh:
        stale_row = stale.get(Inquiry, inquiry_id)  # holds revision 1

        fresh_row = fresh.get(Inquiry, inquiry_id)
        fresh_row.subject = "fresh"
        fresh_row.revision = 2
        fresh.commit()

        stale_row.subject = "stale"
        stale_row.revision = 2
        with pytest.raises(StaleDataError):
            stale.flush()
        stale.rollback()

    with TestingSession() as session:
        assert session.get(Inquiry, inquiry_id).subject == "fresh"


def test_concurrent_updates_with_same_revision_only_one_wins(client):
    inquiry_id = _create_inquiry()
    barrier = threading.Barrier(2)
    outcomes: dict[str, str] = {}

    def writer(name: str) -> None:
        with TestingSession() as session:
            session.get(Inquiry, inquiry_id)
            barrier.wait()  # both writers have read revision 1
            try:
                InquiryService(session).update(inquiry_id, InquiryUpdate(subject=name), expected_revision=1)
                outcomes[name] = "OK"
            except AppError as exc:
                outcomes[name] = exc.code
            except StaleDataError:
                outcomes[name] = "REVISION_CONFLICT"

    threads = [threading.Thread(target=writer, args=(name,)) for name in ("A", "B")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert sorted(outcomes.values()) == ["OK", "REVISION_CONFLICT"]
    with TestingSession() as session:
        row = session.get(Inquiry, inquiry_id)
        winner = next(name for name, outcome in outcomes.items() if outcome == "OK")
        assert row.subject == winner
        assert row.revision == 2


def test_stale_data_error_maps_to_409(client):
    """StaleDataError subclasses SQLAlchemyError; it must not surface as 503."""
    from app.main import app

    @app.get("/__test__/stale")
    def _raise_stale():
        raise StaleDataError("simulated")

    try:
        response = client.get("/__test__/stale")
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", None) != "/__test__/stale"]
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REVISION_CONFLICT"


def test_human_edit_made_during_extraction_is_not_overwritten(client):
    inquiry_id = _create_inquiry()

    def human_edit() -> None:
        with TestingSession() as session:
            InquiryService(session).update(
                inquiry_id,
                InquiryUpdate.model_validate(
                    {"extracted_fields": {"quantity": {"value": "800 套", "status": "CONFIRMED"}}}
                ),
                expected_revision=1,
            )

    class EditDuringCallProvider:
        model_name = "fake-deepseek"

        async def generate_structured(self, **kwargs):
            # The human saves while the LLM is still "thinking". Run it in a
            # separate thread/connection, exactly like a concurrent request.
            thread = threading.Thread(target=human_edit)
            thread.start()
            thread.join(timeout=30)
            assert not thread.is_alive(), "human edit blocked: extraction held a lock across the LLM call"
            return LLMResult(
                data=StructuredInquiryExtraction.model_validate(valid_payload()),
                provider="deepseek", model=self.model_name,
                usage=LLMUsage(1, 1, 2), latency_ms=1, finish_reason="stop", raw_content="{}",
            )

    with TestingSession() as session:
        result = asyncio.run(InquiryExtractionService(session, EditDuringCallProvider()).extract(inquiry_id))
    assert result.extraction_status == "SUCCESS"

    with TestingSession() as session:
        fields = session.get(Inquiry, inquiry_id).extracted_fields
    assert fields["quantity"]["value"] == "800 套"
    assert fields["quantity"]["origin"] == "HUMAN"
    # AI-owned fields from the same run are still applied.
    assert fields["target_market"]["origin"] == "AI"
