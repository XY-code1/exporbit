"""Customer intelligence: background profile and risk signals (no scores)."""
from app.domains.customer.models import (
    ASSESSMENT_STATES,
    PROFILE_FIELDS,
    RISK_CATEGORIES,
    RISK_SEVERITIES,
    CustomerProfile,
    CustomerRiskSignal,
)

__all__ = [
    "ASSESSMENT_STATES",
    "PROFILE_FIELDS",
    "RISK_CATEGORIES",
    "RISK_SEVERITIES",
    "CustomerProfile",
    "CustomerRiskSignal",
]
