"""Customer intelligence API.

No endpoint here returns a risk score. `risk_assessment` reports whether an
assessment ran, and signals carry their own source
(docs/INQUIRY_WORKSPACE_SPEC.md E.1 / E.5).
"""
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session

from app.application.customer_service import CustomerIntelligenceService
from app.core.errors import AppError
from app.domains.customer.schemas import (
    CustomerProfileRead,
    CustomerProfileUpdate,
    RiskSignalCreate,
    RiskSignalRead,
    RiskSignalUpdate,
)
from app.infrastructure.database import get_session

router = APIRouter(tags=["customer-intelligence"])


def _request_id(request: Request) -> str | None:
    return request.headers.get("X-Request-ID")


@router.get("/inquiries/{inquiry_id}/customer-profile", response_model=CustomerProfileRead)
def get_customer_profile(inquiry_id: UUID, session: Session = Depends(get_session)):
    return CustomerIntelligenceService(session).get_profile(inquiry_id)


@router.post("/inquiries/{inquiry_id}/customer-profile/investigate", response_model=CustomerProfileRead)
def investigate_customer(
    inquiry_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
):
    """Refresh AI-owned background fields and AI risk signals."""
    return CustomerIntelligenceService(session, _request_id(request)).investigate(inquiry_id)


@router.patch("/inquiries/{inquiry_id}/customer-profile", response_model=CustomerProfileRead)
def update_customer_profile(
    inquiry_id: UUID,
    payload: CustomerProfileUpdate,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    if if_match is None or not if_match.isdigit():
        raise AppError("REVISION_REQUIRED", "If-Match revision header is required", 428)
    service = CustomerIntelligenceService(session, _request_id(request))
    return service.update_profile(inquiry_id, payload, int(if_match))


@router.post(
    "/inquiries/{inquiry_id}/customer-profile/risk-signals",
    response_model=RiskSignalRead,
    status_code=status.HTTP_201_CREATED,
)
def add_risk_signal(
    inquiry_id: UUID,
    payload: RiskSignalCreate,
    request: Request,
    session: Session = Depends(get_session),
):
    return CustomerIntelligenceService(session, _request_id(request)).add_signal(inquiry_id, payload)


@router.patch(
    "/inquiries/{inquiry_id}/customer-profile/risk-signals/{signal_id}",
    response_model=RiskSignalRead,
)
def update_risk_signal(
    inquiry_id: UUID,
    signal_id: UUID,
    payload: RiskSignalUpdate,
    request: Request,
    session: Session = Depends(get_session),
):
    service = CustomerIntelligenceService(session, _request_id(request))
    return service.update_signal(inquiry_id, signal_id, payload)
