"""Audit recording. Always joins the caller's transaction; never commits."""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.audit.models import AuditLog

# Single-user hackathon edition: there is no auth subsystem yet, so human
# actions are attributed to a fixed local operator. Replace with the
# authenticated principal when tenancy lands.
LOCAL_ACTOR = "local-user"
SYSTEM_ACTOR = "system"
AI_ACTOR = "ai"


class AuditRecorder:
    """Writes audit rows into an existing session.

    Deliberately has no `commit()`: the caller owns the transaction, so a
    business change and its audit row either both land or both roll back.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def record(
        self,
        *,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None = None,
        inquiry_id: uuid.UUID | None = None,
        actor_id: str = LOCAL_ACTOR,
        actor_type: str = "HUMAN",
        before: Any = None,
        after: Any = None,
        request_id: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_id=actor_id,
            actor_type=actor_type,
            inquiry_id=inquiry_id,
            entity_type=entity_type,
            entity_id=entity_id,
            action=action,
            before_json=before,
            after_json=after,
            request_id=request_id,
        )
        self.session.add(entry)
        # Flush so the row participates in the caller's transaction and its id
        # is available, without committing on the caller's behalf.
        self.session.flush()
        return entry

    def list_for_inquiry(self, inquiry_id: uuid.UUID, limit: int = 100) -> list[AuditLog]:
        return list(
            self.session.scalars(
                select(AuditLog)
                .where(AuditLog.inquiry_id == inquiry_id)
                .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
                .limit(limit)
            )
        )
