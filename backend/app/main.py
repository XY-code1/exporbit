from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError

from app.api.actions import router as actions_router
from app.api.communications import router as communications_router
from app.api.customers import router as customers_router
from app.api.evidence import router as evidence_router
from app.api.inquiries import router as inquiries_router
from app.api.inquiry_files import router as inquiry_files_router
from app.api.product_intelligence import router as product_intelligence_router
from app.api.products import router as products_router
from app.api.research import router as research_router
from app.core.config import settings
from app.core.errors import AppError, app_error_handler
from app.infrastructure.database import engine

app = FastAPI(title="Exporbit API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.add_exception_handler(AppError, app_error_handler)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422, content=jsonable_encoder({"error": {"code": "VALIDATION_ERROR", "message": "Request validation failed", "details": {"errors": exc.errors()}, "request_id": request.headers.get("X-Request-ID")}}))


@app.exception_handler(StaleDataError)
async def stale_data_handler(request: Request, exc: StaleDataError):
    # Raised when an optimistic-locked UPDATE matched zero rows: another
    # request changed the row after it was read. Must win over the generic
    # SQLAlchemyError -> 503 mapping below (Starlette resolves handlers by MRO).
    return JSONResponse(status_code=409, content={"error": {"code": "REVISION_CONFLICT", "message": "The record was modified by another request", "details": {}, "request_id": request.headers.get("X-Request-ID")}})


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(status_code=503, content={"error": {"code": "DATABASE_UNAVAILABLE", "message": "Database operation failed", "details": {}, "request_id": request.headers.get("X-Request-ID")}})


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


app.include_router(inquiries_router, prefix="/api/v1")
app.include_router(inquiry_files_router, prefix="/api/v1")
app.include_router(evidence_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")
app.include_router(product_intelligence_router, prefix="/api/v1")
app.include_router(customers_router, prefix="/api/v1")
app.include_router(research_router, prefix="/api/v1")
app.include_router(communications_router, prefix="/api/v1")
app.include_router(actions_router, prefix="/api/v1")

