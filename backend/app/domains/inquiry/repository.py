from __future__ import annotations

import base64
import json
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select, tuple_
from sqlalchemy.orm import Session, joinedload

from app.domains.inquiry.models import Inquiry


def encode_cursor(updated_at: datetime, inquiry_id: UUID) -> str:
    """Opaque keyset cursor. Encodes the exact sort key, not an offset."""
    payload = json.dumps({"u": updated_at.isoformat(), "i": str(inquiry_id)}, separators=(",", ":"))
    return base64.urlsafe_b64encode(payload.encode("utf-8")).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    """Decode a cursor. Raises ValueError on anything malformed."""
    padded = cursor + "=" * (-len(cursor) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return datetime.fromisoformat(data["u"]), UUID(data["i"])
    except Exception as exc:  # noqa: BLE001 - surfaced as a 422 by the caller
        raise ValueError("malformed cursor") from exc


class InquiryRepository:
    def __init__(self, session: Session):
        self.session = session

    def add(self, inquiry: Inquiry) -> Inquiry:
        self.session.add(inquiry)
        self.session.flush()
        return inquiry

    def get(self, inquiry_id: UUID) -> Inquiry | None:
        return self.session.scalar(select(Inquiry).options(joinedload(Inquiry.customer)).where(Inquiry.id == inquiry_id))

    def get_for_update(self, inquiry_id: UUID) -> Inquiry | None:
        """Fresh copy of the row under `SELECT ... FOR UPDATE`.

        `populate_existing` overwrites any stale instance already in the
        identity map, so read-modify-write sees the latest committed state.
        """
        return self.session.scalar(
            select(Inquiry)
            .where(Inquiry.id == inquiry_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    def list(
        self,
        query: str | None,
        status: str | None,
        limit: int,
        cursor: str | None = None,
    ) -> tuple[list[Inquiry], str | None]:
        """Keyset-paginated list, newest first.

        Returns `(items, next_cursor)`. `updated_at` alone is not unique, so the
        sort key and the cursor both include `id` as a tie-breaker; without it
        rows sharing a timestamp could be skipped or repeated across pages.
        """
        stmt = (
            select(Inquiry)
            .options(joinedload(Inquiry.customer))
            .order_by(Inquiry.updated_at.desc(), Inquiry.id.desc())
            .limit(limit + 1)  # fetch one extra to detect a further page
        )
        if status:
            stmt = stmt.where(Inquiry.workflow_status == status)
        if query:
            term = f"%{query}%"
            stmt = stmt.where(or_(Inquiry.subject.ilike(term), Inquiry.raw_text.ilike(term)))
        if cursor:
            after_updated_at, after_id = decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    Inquiry.updated_at < after_updated_at,
                    and_(Inquiry.updated_at == after_updated_at, Inquiry.id < after_id),
                )
            )

        rows = list(self.session.scalars(stmt).unique())
        if len(rows) > limit:
            rows = rows[:limit]
            last = rows[-1]
            return rows, encode_cursor(last.updated_at, last.id)
        return rows, None
