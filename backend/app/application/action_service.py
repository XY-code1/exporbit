"""Business action application service.

Every action is anchored to an insight of the same inquiry, so the chain
Evidence -> Insight -> Action stays traceable (docs/INQUIRY_WORKSPACE_SPEC.md G).
All mutations are written into `audit_logs` inside the caller's transaction.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.action.models import BusinessAction
from app.domains.action.schemas import (
    BusinessActionCreate,
    BusinessActionList,
    BusinessActionRead,
    BusinessActionUpdate,
    InsightRef,
)
from app.domains.audit import AI_ACTOR, LOCAL_ACTOR, AuditRecorder
from app.domains.evidence.models import Insight
from app.domains.inquiry.models import Inquiry

_ALLOWED_TRANSITIONS = {
    "PENDING": {"NEEDS_REVIEW", "DISMISSED", "CONFIRMED"},
    "NEEDS_REVIEW": {"PENDING", "DISMISSED", "CONFIRMED"},
    "CONFIRMED": {"DISMISSED", "NEEDS_REVIEW"},
    "DISMISSED": {"PENDING", "NEEDS_REVIEW"},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ActionService:
    def __init__(self, session: Session, request_id: str | None = None):
        self.session = session
        self.audit = AuditRecorder(session)
        self.request_id = request_id

    def _to_read(self, action: BusinessAction) -> BusinessActionRead:
        insight = None
        row = self.session.get(Insight, action.insight_id)
        if row is not None:
            insight = InsightRef(
                id=row.id, statement=row.statement, status=row.status, origin=row.origin
            )
        return BusinessActionRead(
            id=action.id,
            inquiry_id=action.inquiry_id,
            insight_id=action.insight_id,
            title=action.title,
            rationale=action.rationale,
            status=action.status,
            priority=action.priority,
            action_object=action.action_object,
            owner_id=action.owner_id,
            origin=action.origin,
            confirmed_at=action.confirmed_at,
            revision=action.revision,
            insight=insight,
            created_at=action.created_at,
            updated_at=action.updated_at,
        )

    def list_for_inquiry(self, inquiry_id: UUID) -> BusinessActionList:
        self._require_inquiry(inquiry_id)
        rows = self.session.scalars(
            select(BusinessAction)
            .where(BusinessAction.inquiry_id == inquiry_id)
            .order_by(BusinessAction.created_at, BusinessAction.id)
        ).all()
        return BusinessActionList(items=[self._to_read(row) for row in rows])

    def get(self, action_id: UUID) -> BusinessActionRead:
        return self._to_read(self._require_action(action_id))

    def create(
        self,
        inquiry_id: UUID,
        payload: BusinessActionCreate,
        *,
        actor_id: str = LOCAL_ACTOR,
        actor_type: str = "HUMAN",
    ) -> BusinessActionRead:
        self._require_inquiry(inquiry_id)
        insight = self._require_insight(inquiry_id, payload.insight_id)

        action = BusinessAction(
            inquiry_id=inquiry_id,
            insight_id=insight.id,
            title=payload.title,
            rationale=payload.rationale,
            status="PENDING",
            priority=payload.priority,
            action_object=payload.action_object,
            origin=payload.origin,
        )
        self.session.add(action)
        self.session.flush()
        self.audit.record(
            action="ACTION_CREATED",
            entity_type="business_action",
            entity_id=action.id,
            inquiry_id=inquiry_id,
            actor_id=actor_id,
            actor_type=actor_type,
            after={
                "title": action.title,
                "status": action.status,
                "priority": action.priority,
                "action_object": action.action_object,
                "insight_id": str(insight.id),
                "origin": action.origin,
            },
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(action)
        return self._to_read(action)

    def update(
        self,
        action_id: UUID,
        payload: BusinessActionUpdate,
        expected_revision: int,
        *,
        actor_id: str = LOCAL_ACTOR,
        actor_type: str = "HUMAN",
    ) -> BusinessActionRead:
        action = self._require_action(action_id)
        if action.revision != expected_revision:
            raise AppError(
                "REVISION_CONFLICT",
                "Business action was modified by another request",
                409,
                {"expected_revision": expected_revision, "current_revision": action.revision},
            )

        before = {
            "title": action.title,
            "rationale": action.rationale,
            "status": action.status,
            "priority": action.priority,
            "action_object": action.action_object,
        }

        if payload.status is not None and payload.status != action.status:
            allowed = _ALLOWED_TRANSITIONS.get(action.status, set())
            if payload.status not in allowed:
                raise AppError(
                    "ACTION_STATUS_INVALID",
                    "Unsupported action status transition",
                    400,
                    {"from": action.status, "to": payload.status, "allowed": sorted(allowed)},
                )
            action.status = payload.status
            if payload.status == "CONFIRMED":
                action.confirmed_at = _now()
                action.owner_id = actor_id
            else:
                action.confirmed_at = None

        if payload.title is not None:
            action.title = payload.title.strip()
        if payload.rationale is not None:
            action.rationale = payload.rationale
        if payload.priority is not None:
            action.priority = payload.priority
        if payload.action_object is not None:
            action.action_object = payload.action_object

        action.revision = expected_revision + 1
        self.session.flush()
        self.audit.record(
            action="ACTION_UPDATED",
            entity_type="business_action",
            entity_id=action.id,
            inquiry_id=action.inquiry_id,
            actor_id=actor_id,
            actor_type=actor_type,
            before=before,
            after={
                "title": action.title,
                "rationale": action.rationale,
                "status": action.status,
                "priority": action.priority,
                "action_object": action.action_object,
            },
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(action)
        return self._to_read(action)

    def _require_inquiry(self, inquiry_id: UUID) -> Inquiry:
        inquiry = self.session.get(Inquiry, inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        return inquiry

    def _require_action(self, action_id: UUID) -> BusinessAction:
        action = self.session.get(BusinessAction, action_id)
        if action is None:
            raise AppError("ACTION_NOT_FOUND", "Business action not found", 404)
        return action

    def _require_insight(self, inquiry_id: UUID, insight_id: UUID) -> Insight:
        insight = self.session.get(Insight, insight_id)
        if insight is None:
            raise AppError("INSIGHT_NOT_FOUND", "Insight not found", 404, {"insight_id": str(insight_id)})
        if insight.inquiry_id != inquiry_id:
            raise AppError(
                "INSIGHT_INQUIRY_MISMATCH",
                "Insight does not belong to this inquiry",
                409,
                {"insight_id": str(insight_id), "inquiry_id": str(inquiry_id)},
            )
        return insight
