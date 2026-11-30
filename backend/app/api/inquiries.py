import os
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, Query, Request, UploadFile, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_llm_provider
from app.application.inquiry_file_import_service import (
    SUPPORTED_EXTENSIONS,
    IncomingFile,
    InquiryFileImportService,
    MAX_IMPORT_FILES,
)
from app.application.inquiry_service import InquiryService
from app.application.inquiry_extraction_service import InquiryExtractionService
from app.core.config import settings
from app.core.errors import AppError
from app.domains.inquiry.file_schemas import InquiryFileImportBatch, UploadLimits
from app.domains.inquiry.schemas import (
    InquiryCreate,
    InquiryList,
    InquiryRead,
    InquirySnapshot,
    InquiryUpdate,
    WorkflowStatus,
)
from app.domains.extraction.v2_schemas import ExtractionHistoryResponse, ExtractionResponse
from app.infrastructure.database import get_session
from app.providers.documents.contracts import MAX_FILE_BYTES

router = APIRouter(prefix="/inquiries", tags=["inquiries"])


def _request_id(request: Request) -> str | None:
    return request.headers.get("X-Request-ID")


@router.post("", response_model=InquiryRead, status_code=status.HTTP_201_CREATED)
def create_inquiry(payload: InquiryCreate, request: Request, session: Session = Depends(get_session)):
    return InquiryService(session, _request_id(request)).create(payload)


@router.post("/import", response_model=InquiryFileImportBatch, status_code=status.HTTP_201_CREATED)
def import_inquiry_files(
    files: list[UploadFile] = File(...),
    session: Session = Depends(get_session),
    request: Request = None,  # injected by FastAPI; last so direct calls stay positional
):
    request_id = request.headers.get("X-Request-ID") if request is not None else None
    if not files:
        raise AppError("FILES_REQUIRED", "At least one file is required", 422)
    if len(files) > MAX_IMPORT_FILES:
        raise AppError("TOO_MANY_FILES", f"A maximum of {MAX_IMPORT_FILES} files can be imported at once", 422)

    # Starlette keeps small multipart uploads in memory by default. Spill every
    # upload to its temporary file before processing the batch sequentially.
    for upload in files:
        rollover = getattr(upload.file, "rollover", None)
        if callable(rollover):
            rollover()

    def iter_incoming_files():
        for upload in files:
            upload.file.seek(0, os.SEEK_END)
            byte_size = max(0, upload.file.tell())
            upload.file.seek(0)
            data = None if byte_size > MAX_FILE_BYTES else upload.file.read(MAX_FILE_BYTES + 1)
            yield IncomingFile(
                filename=upload.filename or "upload",
                content_type=upload.content_type,
                byte_size=byte_size,
                data=data,
            )
            # Do not keep a reference to the prior file while reading the next.
            del data

    service = InquiryFileImportService(session, settings.file_storage_path, request_id=request_id)
    items = service.import_files(iter_incoming_files())
    return InquiryFileImportBatch(items=items)


@router.get("/upload-limits", response_model=UploadLimits)
def get_upload_limits():
    """Single source of truth for client-side pre-checks.

    The prototype previously hard-coded these, so server and client limits
    could drift apart silently.
    """
    return UploadLimits(
        max_file_bytes=MAX_FILE_BYTES,
        max_files_per_batch=MAX_IMPORT_FILES,
        supported_extensions=sorted(SUPPORTED_EXTENSIONS),
    )


@router.get("", response_model=InquiryList)
def list_inquiries(
    q: str | None = Query(default=None, max_length=200),
    workflow_status: WorkflowStatus | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=200),
    session: Session = Depends(get_session),
):
    return InquiryService(session).list(q, workflow_status, limit, cursor)


@router.get("/failed-files", response_model=InquiryFileImportBatch)
def list_failed_unlinked_files(
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_session),
):
    """Failed uploads with no parent inquiry, otherwise unreachable in the UI."""
    items = InquiryFileImportService(session, settings.file_storage_path).list_failed_unlinked(limit)
    return InquiryFileImportBatch(items=items)


@router.get("/{inquiry_id}/files", response_model=InquiryFileImportBatch)
def list_inquiry_files(inquiry_id: UUID, session: Session = Depends(get_session)):
    items = InquiryFileImportService(session, settings.file_storage_path).list_files(inquiry_id)
    return InquiryFileImportBatch(items=items)


@router.get("/{inquiry_id}/snapshot", response_model=InquirySnapshot)
def get_inquiry_snapshot(inquiry_id: UUID, session: Session = Depends(get_session)):
    return InquiryService(session).snapshot(inquiry_id)


@router.get("/{inquiry_id}", response_model=InquiryRead)
def get_inquiry(inquiry_id: UUID, session: Session = Depends(get_session)):
    return InquiryService(session).get(inquiry_id)


@router.patch("/{inquiry_id}", response_model=InquiryRead)
def update_inquiry(
    inquiry_id: UUID,
    payload: InquiryUpdate,
    request: Request,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    if if_match is None or not if_match.isdigit():
        raise AppError("REVISION_REQUIRED", "If-Match revision header is required", 428)
    return InquiryService(session, _request_id(request)).update(inquiry_id, payload, int(if_match))


@router.get("/{inquiry_id}/extractions/latest", response_model=ExtractionResponse | None)
def get_latest_inquiry_extraction(inquiry_id: UUID, session: Session = Depends(get_session)):
    return InquiryExtractionService(session).get_latest(inquiry_id)


@router.get("/{inquiry_id}/extractions", response_model=ExtractionHistoryResponse)
def list_inquiry_extractions(inquiry_id: UUID, session: Session = Depends(get_session)):
    items = InquiryExtractionService(session).list_history(inquiry_id)
    return ExtractionHistoryResponse(items=items, total=len(items))


@router.get("/{inquiry_id}/extractions/{extraction_id}", response_model=ExtractionResponse)
def get_inquiry_extraction(
    inquiry_id: UUID,
    extraction_id: UUID,
    session: Session = Depends(get_session),
):
    return InquiryExtractionService(session).get_record(inquiry_id, extraction_id)


@router.post("/{inquiry_id}/extract", response_model=ExtractionResponse)
async def extract_inquiry(
    inquiry_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
    provider=Depends(get_llm_provider),
):
    return await InquiryExtractionService(session, provider, _request_id(request)).extract(inquiry_id)
