from uuid import UUID

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_llm_provider
from app.application.communication_service import CommunicationService
from app.core.errors import AppError
from app.domains.communication.schemas import (
    CommunicationCreate,
    CommunicationDraftRead,
    CommunicationGenerateRequest,
    CommunicationList,
    CommunicationRead,
    CommunicationVersionCreate,
    CommunicationVersionList,
    CommunicationVersionRead,
)
from app.infrastructure.database import get_session
from app.providers.contracts import LLMProvider

router = APIRouter(tags=["communications"])


@router.get("/inquiries/{inquiry_id}/communications", response_model=CommunicationList)
def list_inquiry_communications(inquiry_id: UUID, session: Session = Depends(get_session)):
    return CommunicationService(session).list_for_inquiry(inquiry_id)


@router.post(
    "/inquiries/{inquiry_id}/communications",
    response_model=CommunicationRead,
    status_code=status.HTTP_201_CREATED,
)
def get_or_create_inquiry_communication(
    inquiry_id: UUID,
    payload: CommunicationCreate | None = None,
    session: Session = Depends(get_session),
):
    return CommunicationService(session).get_or_create(inquiry_id, payload or CommunicationCreate())


@router.get("/communications/{communication_id}", response_model=CommunicationRead)
def get_communication(communication_id: UUID, session: Session = Depends(get_session)):
    return CommunicationService(session).get(communication_id)


@router.post("/communications/{communication_id}/generate", response_model=CommunicationDraftRead)
async def generate_communication_draft(
    communication_id: UUID,
    payload: CommunicationGenerateRequest,
    session: Session = Depends(get_session),
    provider: LLMProvider = Depends(get_llm_provider),
):
    return await CommunicationService(session).generate(
        communication_id,
        language=payload.language,
        tone=payload.tone,
        evidence_ids=payload.evidence_ids,
        insight_ids=payload.insight_ids,
        provider=provider,
    )


@router.get("/communications/{communication_id}/versions", response_model=CommunicationVersionList)
def list_communication_versions(communication_id: UUID, session: Session = Depends(get_session)):
    return CommunicationService(session).list_versions(communication_id)


@router.post(
    "/communications/{communication_id}/versions",
    response_model=CommunicationVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def save_communication_version(
    communication_id: UUID,
    payload: CommunicationVersionCreate,
    session: Session = Depends(get_session),
):
    return CommunicationService(session).save_version(communication_id, payload)


@router.post(
    "/communications/{communication_id}/versions/{version_id}/restore",
    response_model=CommunicationVersionRead,
)
def restore_communication_version(
    communication_id: UUID,
    version_id: UUID,
    session: Session = Depends(get_session),
):
    return CommunicationService(session).restore_version(communication_id, version_id)


@router.post("/communications/{communication_id}/confirm", response_model=CommunicationRead)
def confirm_communication(
    communication_id: UUID,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    return _set_status(session, communication_id, "FINAL_CONFIRMED", if_match)


@router.post("/communications/{communication_id}/revoke", response_model=CommunicationRead)
def revoke_communication(
    communication_id: UUID,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    return _set_status(session, communication_id, "SAVED", if_match)


def _set_status(session: Session, communication_id: UUID, status: str, if_match: str | None) -> CommunicationRead:
    if if_match is None or not if_match.isdigit():
        raise AppError("REVISION_REQUIRED", "If-Match revision header is required", 428)
    return CommunicationService(session).set_status(communication_id, status, int(if_match))
