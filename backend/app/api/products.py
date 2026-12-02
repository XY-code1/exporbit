from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.orm import Session

from app.application.product_service import ProductService
from app.core.errors import AppError
from app.domains.product.schemas import (
    ProductCreate,
    ProductImportRequest,
    ProductImportResult,
    ProductList,
    ProductMatchCreate,
    ProductMatchList,
    ProductMatchRead,
    ProductMatchUpdate,
    ProductRead,
    ProductUpdate,
)
from app.infrastructure.database import get_session

router = APIRouter(tags=["products"])


@router.get("/products", response_model=ProductList)
def list_products(session: Session = Depends(get_session)):
    return ProductService(session).list_products()


@router.post("/products", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, session: Session = Depends(get_session)):
    return ProductService(session).create_product(payload)


@router.get("/inquiries/{inquiry_id}/product-matches", response_model=ProductMatchList)
def list_inquiry_product_matches(inquiry_id: UUID, session: Session = Depends(get_session)):
    return ProductService(session).list_matches(inquiry_id)


@router.post(
    "/inquiries/{inquiry_id}/product-matches",
    response_model=ProductMatchRead,
    status_code=status.HTTP_201_CREATED,
)
def add_inquiry_product_match(
    inquiry_id: UUID,
    payload: ProductMatchCreate,
    session: Session = Depends(get_session),
):
    return ProductService(session).add_match(inquiry_id, payload)


@router.patch("/inquiries/{inquiry_id}/product-matches/{match_id}", response_model=ProductMatchRead)
def update_inquiry_product_match(
    inquiry_id: UUID,
    match_id: UUID,
    payload: ProductMatchUpdate,
    if_match: str | None = Header(default=None, alias="If-Match"),
    session: Session = Depends(get_session),
):
    if if_match is None or not if_match.isdigit():
        raise AppError("REVISION_REQUIRED", "If-Match revision header is required", 428)
    return ProductService(session).update_match(inquiry_id, match_id, payload, int(if_match))


@router.post(
    "/inquiries/{inquiry_id}/product-matches/{match_id}/reevaluate",
    response_model=ProductMatchRead,
)
def reevaluate_inquiry_product_match(
    inquiry_id: UUID,
    match_id: UUID,
    session: Session = Depends(get_session),
):
    """用最新一次成功抽取重算 AI 维度；人工确认的维度保持不变。"""
    return ProductService(session).reevaluate_match(inquiry_id, match_id)


@router.delete("/inquiries/{inquiry_id}/product-matches/{match_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inquiry_product_match(inquiry_id: UUID, match_id: UUID, session: Session = Depends(get_session)):
    ProductService(session).delete_match(inquiry_id, match_id)


@router.put("/products/{product_id}", response_model=ProductRead)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    request: Request,
    session: Session = Depends(get_session),
):
    return ProductService(session, request.headers.get("X-Request-ID")).update_product(product_id, payload)


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(product_id: UUID, request: Request, session: Session = Depends(get_session)):
    ProductService(session, request.headers.get("X-Request-ID")).delete_product(product_id)


@router.post("/products/import", response_model=ProductImportResult)
def import_products(
    payload: ProductImportRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    """CSV 批量建档；已存在的 SKU 跳过，不覆盖人工维护的资料。"""
    return ProductService(session, request.headers.get("X-Request-ID")).import_products(payload.csv)
