"""Knowledge research API.

A research run that only partly succeeded returns 200 with
`status=PARTIAL_SUCCESS`: a degraded run is a normal outcome, not a client
error (docs/PROVIDER_DESIGN.md section 6).
"""
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.orm import Session

from app.application.research_service import ResearchService
from app.core.errors import AppError
from app.domains.research.schemas import (
    BusinessQuestionCreate,
    BusinessQuestionList,
    BusinessQuestionRead,
    BusinessQuestionUpdate,
    CandidateDecision,
    DiscoveryCandidateList,
    DiscoveryCandidateRead,
    ResearchRunList,
    ResearchRunRead,
    ResearchRunRequest,
)
from app.infrastructure.database import get_session

router = APIRouter(tags=["knowledge-research"])


def _request_id(request: Request) -> str | None:
    return request.headers.get("X-Request-ID")


# -- business questions ----------------------------------------------------


@router.get("/inquiries/{inquiry_id}/business-questions", response_model=BusinessQuestionList)
def list_business_questions(inquiry_id: UUID, session: Session = Depends(get_session)):
    return BusinessQuestionList(items=ResearchService(session).list_questions(inquiry_id))


@router.post(
    "/inquiries/{inquiry_id}/business-questions",
    response_model=BusinessQuestionRead,
    status_code=status.HTTP_201_CREATED,
)
def add_business_question(
    inquiry_id: UUID,
    payload: BusinessQuestionCreate,
    request: Request,
    session: Session = Depends(get_session),
):
    return ResearchService(session, _request_id(request)).add_question(inquiry_id, payload)


@router.patch("/inquiries/{inquiry_id}/business-questions/{question_id}", response_model=BusinessQuestionRead)
def update_business_question(
    inquiry_id: UUID,
    question_id: UUID,
    payload: BusinessQuestionUpdate,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    if if_match is None or not if_match.isdigit():
        raise AppError("REVISION_REQUIRED", "If-Match revision header is required", 428)
    return ResearchService(session, _request_id(request)).update_question(
        inquiry_id, question_id, payload, int(if_match)
    )


@router.delete(
    "/inquiries/{inquiry_id}/business-questions/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_business_question(inquiry_id: UUID, question_id: UUID, session: Session = Depends(get_session)):
    ResearchService(session).delete_question(inquiry_id, question_id)


# -- research runs ---------------------------------------------------------


@router.post("/inquiries/{inquiry_id}/research-runs", response_model=ResearchRunRead)
async def run_research(
    inquiry_id: UUID,
    payload: ResearchRunRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    return await ResearchService(session, _request_id(request)).run_research(inquiry_id, payload)


@router.get("/inquiries/{inquiry_id}/research-runs", response_model=ResearchRunList)
def list_research_runs(
    inquiry_id: UUID,
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_session),
):
    return ResearchRunList(items=ResearchService(session).list_runs(inquiry_id, limit))


# -- discovery candidates --------------------------------------------------


@router.get("/inquiries/{inquiry_id}/discovery-candidates", response_model=DiscoveryCandidateList)
def list_discovery_candidates(
    inquiry_id: UUID,
    state: str | None = Query(default=None, pattern="^(PENDING|ACCEPTED|REJECTED)$"),
    session: Session = Depends(get_session),
):
    return DiscoveryCandidateList(items=ResearchService(session).list_candidates(inquiry_id, state))


@router.post(
    "/inquiries/{inquiry_id}/discovery-candidates/{candidate_id}/decision",
    response_model=DiscoveryCandidateRead,
)
def decide_discovery_candidate(
    inquiry_id: UUID,
    candidate_id: UUID,
    payload: CandidateDecision,
    request: Request,
    session: Session = Depends(get_session),
):
    return ResearchService(session, _request_id(request)).decide_candidate(inquiry_id, candidate_id, payload)
