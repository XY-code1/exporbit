"""Business action API."""
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.application.action_service import ActionService
from app.core.errors import AppError
from app.domains.action.schemas import (
    BusinessActionCreate,
    BusinessActionList,
    BusinessActionRead,
    BusinessActionUpdate,
)
from app.infrastructure.database import get_session

router = APIRouter(tags=["actions"])


def _request_id(request: Request) -> str | None:
    return request.headers.get("X-Request-ID")


@router.get("/inquiries/{inquiry_id}/actions", response_model=BusinessActionList)
def list_inquiry_actions(inquiry_id: UUID, session: Session = Depends(get_session)):
    return ActionService(session).list_for_inquiry(inquiry_id)


@router.post("/inquiries/{inquiry_id}/actions", response_model=BusinessActionRead, status_code=201)
def create_action(
    inquiry_id: UUID,
    payload: BusinessActionCreate,
    request: Request,
    session: Session = Depends(get_session),
):
    return ActionService(session, _request_id(request)).create(inquiry_id, payload)


@router.get("/actions/{action_id}", response_model=BusinessActionRead)
def get_action(action_id: UUID, session: Session = Depends(get_session)):
    return ActionService(session).get(action_id)


@router.patch("/actions/{action_id}", response_model=BusinessActionRead)
def update_action(
    action_id: UUID,
    payload: BusinessActionUpdate,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    if if_match is None or not if_match.isdigit():
        raise AppError("REVISION_REQUIRED", "If-Match revision header is required", 428)
    return ActionService(session, _request_id(request)).update(action_id, payload, int(if_match))
