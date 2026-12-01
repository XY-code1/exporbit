"""Cross-inquiry product intelligence API (read-only)."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.application.product_intelligence_service import ProductIntelligenceService
from app.domains.product.intelligence_schemas import (
    DemandThemes,
    ProductIntelligenceSummaryList,
)
from app.infrastructure.database import get_session

router = APIRouter(prefix="/product-intelligence", tags=["product-intelligence"])


@router.get("/summary", response_model=ProductIntelligenceSummaryList)
def product_intelligence_summary(session: Session = Depends(get_session)):
    """Per-product aggregates across every inquiry (catalog gaps, demand size)."""
    return ProductIntelligenceService(session).summary()


@router.get("/demand-themes", response_model=DemandThemes)
def product_demand_themes(session: Session = Depends(get_session)):
    """Recurring specification / certification / market demand across inquiries."""
    return ProductIntelligenceService(session).demand_themes()
