"""Inquiry file operations that are not scoped under a single inquiry.

Re-parsing targets the file itself: a failed upload has no parent inquiry yet
(`inquiry_id` is NULL), so it cannot live under `/inquiries/{id}/...`.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.application.inquiry_file_import_service import InquiryFileImportService
from app.core.config import settings
from app.domains.inquiry.file_schemas import InquiryFileImportItem
from app.infrastructure.database import get_session

router = APIRouter(prefix="/inquiry-files", tags=["inquiry-files"])


@router.post("/{file_id}/reparse", response_model=InquiryFileImportItem)
def reparse_inquiry_file(
    file_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
):
    """Retry parsing from the stored blob, without re-uploading."""
    service = InquiryFileImportService(
        session, settings.file_storage_path, request.headers.get("X-Request-ID")
    )
    return service.reparse(file_id)
