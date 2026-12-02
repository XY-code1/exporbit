import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm.exc import StaleDataError

from app.api.actions import router as actions_router
from app.api.communications import router as communications_router
from app.api.customers import router as customers_router
from app.api.evidence import router as evidence_router
from app.api.inquiries import router as inquiries_router
from app.api.knowledge import router as knowledge_router
from app.api.inquiry_files import router as inquiry_files_router
from app.api.product_intelligence import router as product_intelligence_router
from app.api.products import router as products_router
from app.api.research import router as research_router
from app.core.config import settings
from app.core.errors import AppError, app_error_handler
from app.infrastructure.database import SessionLocal, engine

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # 演示数据只影响本地/评审环境；失败不阻止启动。
    if settings.seed_demo_data:
        try:
            from app.bootstrap_demo import seed_demo_data

            seed_demo_data(SessionLocal)
        except Exception:  # noqa: BLE001 - 演示数据不应阻断服务启动
            logger.exception("demo data seeding failed")
    yield


app = FastAPI(title="Exporbit API", version="0.1.0", lifespan=lifespan)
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
app.include_router(knowledge_router, prefix="/api/v1")
app.include_router(inquiry_files_router, prefix="/api/v1")
app.include_router(evidence_router, prefix="/api/v1")
app.include_router(products_router, prefix="/api/v1")
app.include_router(product_intelligence_router, prefix="/api/v1")
app.include_router(customers_router, prefix="/api/v1")
app.include_router(research_router, prefix="/api/v1")
app.include_router(communications_router, prefix="/api/v1")
app.include_router(actions_router, prefix="/api/v1")


# ---- 前端静态资源（Docker 一体镜像）-------------------------------------
# 仅当构建产物存在时启用；本地 `npm run dev` 不受影响。
_FRONTEND_DIR = (
    Path(settings.frontend_static_dir)
    if settings.frontend_static_dir
    else Path(__file__).resolve().parents[1] / "frontend"
)
if _FRONTEND_DIR.is_dir():
    _assets = _FRONTEND_DIR / "assets"
    if _assets.is_dir():
        app.mount("/assets", StaticFiles(directory=_assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def _spa(full_path: str):
        if full_path.startswith("api/") or full_path in {"health", "docs", "openapi.json"}:
            from fastapi import HTTPException

            raise HTTPException(status_code=404)
        target = _FRONTEND_DIR / full_path
        if full_path and target.is_file():
            return FileResponse(target)
        return FileResponse(_FRONTEND_DIR / "index.html")
