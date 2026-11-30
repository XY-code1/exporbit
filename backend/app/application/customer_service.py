"""Customer intelligence service.

Derives background fields from the latest successful extraction, keeps human
corrections authoritative, and records risk signals as evidence-bearing
observations. It never produces a risk score, and never reports "no risk":
absence of signals is `NO_SIGNALS_FOUND`, which is a statement about the
assessment, not about the customer (docs/INQUIRY_WORKSPACE_SPEC.md E.5).
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains.audit import AI_ACTOR, LOCAL_ACTOR, AuditRecorder
from app.domains.customer.models import PROFILE_FIELDS, CustomerProfile, CustomerRiskSignal
from app.domains.customer.schemas import (
    CustomerProfileRead,
    CustomerProfileUpdate,
    EntityCandidate,
    ProfileField,
    RiskSignalCreate,
    RiskSignalRead,
    RiskSignalUpdate,
)
from app.domains.extraction.repository import InquiryExtractionRepository
from app.domains.inquiry.models import Customer, Inquiry

ORIGIN_HUMAN = "HUMAN"
_ABSENT = frozenset({"INSUFFICIENT_DATA", "UNAVAILABLE"})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _extraction_value(section: dict, key: str) -> tuple[str | None, str]:
    """Return (value, status) from a V2 StatusValue-shaped dict."""
    field = section.get(key) or {}
    if not isinstance(field, dict):
        return None, "INSUFFICIENT_DATA"
    value = field.get("value")
    status = field.get("status") or "INSUFFICIENT_DATA"
    if value is None:
        return None, "INSUFFICIENT_DATA"
    return str(value), status


def derive_profile_fields(extraction: dict | None) -> dict[str, dict]:
    """Project an extraction into customer background fields.

    Only what the customer actually stated. A customer's own claim is first
    party information, not externally verified fact, so nothing here is ever
    promoted to CONFIRMED by the system (docs/PROVIDER_DESIGN.md:63).
    """
    blank = {
        name: ProfileField(status="INSUFFICIENT_DATA", origin="AI").model_dump(mode="json")
        for name in PROFILE_FIELDS
    }
    if not extraction:
        return blank

    customer = extraction.get("customer") or {}
    business = extraction.get("business") or {}

    def claim(value: str | None, status: str) -> dict:
        if value is None:
            return ProfileField(status="INSUFFICIENT_DATA", origin="AI").model_dump(mode="json")
        # Downgrade: a buyer asserting its own name is not third-party proof.
        downgraded = "NEEDS_CONFIRMATION" if status == "CONFIRMED" else status
        return ProfileField(
            value=value,
            status=downgraded,
            origin="AI",
            source_category="CUSTOMER_INQUIRY",
            note="来自客户询盘原文，尚未经外部核实。",
            updated_at=_now(),
        ).model_dump(mode="json")

    name_value, name_status = _extraction_value(customer, "company_name")
    country_value, country_status = _extraction_value(customer, "country")
    email_value, email_status = _extraction_value(customer, "email")
    intent_value, intent_status = _extraction_value(business, "purchasing_intent")

    derived = dict(blank)
    derived["legal_name"] = claim(name_value, name_status)
    derived["country"] = claim(country_value, country_status)
    derived["contact_channel"] = claim(email_value, email_status)
    derived["purchasing_intent"] = claim(intent_value, intent_status)
    return derived


def derive_risk_signals(extraction: dict | None, fields: dict) -> list[RiskSignalCreate]:
    """Boundary-checked signals.

    Deliberately conservative: each signal states a verifiable gap or
    inconsistency. No signal asserts intent, fraud, or a probability.
    """
    signals: list[RiskSignalCreate] = []

    def field_value(name: str):
        entry = fields.get(name)
        return entry.get("value") if isinstance(entry, dict) else None

    if not field_value("legal_name") or not field_value("country"):
        signals.append(
            RiskSignalCreate(
                category="IDENTITY_UNVERIFIED",
                severity="ATTENTION",
                summary="客户主体信息不完整：缺少公司全称或国家，无法进行主体核实。",
                source_category="CUSTOMER_INQUIRY",
            )
        )

    if not field_value("contact_channel"):
        signals.append(
            RiskSignalCreate(
                category="INSUFFICIENT_INFORMATION",
                severity="INFO",
                summary="未获取到可用联系方式，后续核实与报价沟通受限。",
                source_category="CUSTOMER_INQUIRY",
            )
        )

    if not extraction:
        return signals

    business = extraction.get("business") or {}
    intent_value, _ = _extraction_value(business, "purchasing_intent")
    if intent_value is None:
        signals.append(
            RiskSignalCreate(
                category="INTENT_UNCLEAR",
                severity="ATTENTION",
                summary="询盘未表达明确采购意图，需进一步澄清后再投入报价成本。",
                source_category="CUSTOMER_INQUIRY",
            )
        )

    # Email domain vs. stated website: a factual inconsistency, not a judgement.
    customer = extraction.get("customer") or {}
    email, _ = _extraction_value(customer, "email")
    website = field_value("website")
    if email and website and "@" in email:
        domain = email.rsplit("@", 1)[-1].lower().strip()
        site = website.lower().replace("https://", "").replace("http://", "").strip("/ ")
        if domain and site and domain not in site and site not in domain:
            signals.append(
                RiskSignalCreate(
                    category="CONTACT_INCONSISTENT",
                    severity="ATTENTION",
                    summary=f"邮箱域名（{domain}）与登记官网（{site}）不一致，建议核实主体归属。",
                    source_category="CUSTOMER_INQUIRY",
                )
            )

    return signals


class CustomerIntelligenceService:
    def __init__(self, session: Session, request_id: str | None = None):
        self.session = session
        self.audit = AuditRecorder(session)
        self.request_id = request_id

    # -- reads -------------------------------------------------------------

    def get_profile(self, inquiry_id: UUID) -> CustomerProfileRead:
        inquiry = self._require_inquiry(inquiry_id)
        profile = self._find_profile(inquiry_id)
        if profile is None:
            profile = self._create_empty(inquiry)
        return self._to_read(profile)

    def _to_read(self, profile: CustomerProfile) -> CustomerProfileRead:
        stored = profile.fields or {}
        fields: dict[str, ProfileField] = {}
        missing: list[str] = []
        human_edited: list[str] = []
        for name in PROFILE_FIELDS:
            raw = stored.get(name)
            field = ProfileField(**raw) if isinstance(raw, dict) else ProfileField()
            fields[name] = field
            if field.value is None or field.status in _ABSENT:
                missing.append(name)
            if field.origin == ORIGIN_HUMAN:
                human_edited.append(name)

        signals = self.session.scalars(
            select(CustomerRiskSignal)
            .where(CustomerRiskSignal.profile_id == profile.id)
            .order_by(CustomerRiskSignal.created_at, CustomerRiskSignal.id)
        ).all()

        return CustomerProfileRead(
            id=profile.id,
            inquiry_id=profile.inquiry_id,
            customer_id=profile.customer_id,
            fields=fields,
            risk_assessment=profile.risk_assessment,
            risk_note=profile.risk_note,
            entity_candidates=[EntityCandidate(**item) for item in (profile.entity_candidates or [])],
            risk_signals=[RiskSignalRead.model_validate(row) for row in signals],
            missing_fields=missing,
            human_edited_fields=human_edited,
            revision=profile.revision,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    # -- investigation -----------------------------------------------------

    def investigate(self, inquiry_id: UUID) -> CustomerProfileRead:
        """Refresh AI-owned fields and regenerate AI risk signals.

        Human-owned fields are never touched. Human-created or acknowledged
        signals are preserved; only OPEN AI signals are replaced.
        """
        inquiry = self._require_inquiry(inquiry_id)
        profile = self._find_profile(inquiry_id) or self._create_empty(inquiry)

        record = InquiryExtractionRepository(self.session).get_latest(inquiry_id)
        extraction = (
            record.structured_data
            if record is not None and record.status == "SUCCESS" and record.structured_data
            else None
        )

        before_fields = dict(profile.fields or {})
        proposal = derive_profile_fields(extraction)
        merged: dict = {}
        for name in PROFILE_FIELDS:
            current = before_fields.get(name)
            if isinstance(current, dict) and current.get("origin") == ORIGIN_HUMAN and current.get("value") is not None:
                merged[name] = current  # human correction wins
                continue
            merged[name] = proposal.get(name, current)
        # Preserve any unknown historical keys rather than dropping them.
        for key, value in before_fields.items():
            merged.setdefault(key, value)
        profile.fields = merged

        # Replace only OPEN AI signals; keep human and acknowledged ones.
        existing = self.session.scalars(
            select(CustomerRiskSignal).where(CustomerRiskSignal.profile_id == profile.id)
        ).all()
        for row in existing:
            if row.origin == "AI" and row.acknowledgement == "OPEN":
                self.session.delete(row)
        self.session.flush()

        for signal in derive_risk_signals(extraction, merged):
            self.session.add(
                CustomerRiskSignal(
                    profile_id=profile.id,
                    category=signal.category,
                    severity=signal.severity,
                    summary=signal.summary,
                    source_category=signal.source_category,
                    source_ref=signal.source_ref,
                    evidence_id=signal.evidence_id,
                    origin="AI",
                    acknowledgement="OPEN",
                )
            )
        self.session.flush()

        remaining = self.session.scalar(
            select(CustomerRiskSignal.id).where(CustomerRiskSignal.profile_id == profile.id).limit(1)
        )
        if extraction is None:
            # Nothing to assess yet: do not claim a clean result.
            profile.risk_assessment = "UNASSESSED"
        else:
            profile.risk_assessment = "SIGNALS_FOUND" if remaining else "NO_SIGNALS_FOUND"

        profile.revision += 1
        self.session.flush()
        self.audit.record(
            action="CUSTOMER_INVESTIGATED",
            entity_type="customer_profile",
            entity_id=profile.id,
            inquiry_id=inquiry_id,
            actor_id=AI_ACTOR,
            actor_type="AI",
            before={"fields": before_fields},
            after={"fields": merged, "risk_assessment": profile.risk_assessment},
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(profile)
        return self._to_read(profile)

    # -- human edits -------------------------------------------------------

    def update_profile(
        self, inquiry_id: UUID, payload: CustomerProfileUpdate, expected_revision: int
    ) -> CustomerProfileRead:
        self._require_inquiry(inquiry_id)
        profile = self._find_profile(inquiry_id)
        if profile is None:
            raise AppError("CUSTOMER_PROFILE_NOT_FOUND", "Customer profile not found", 404)
        if profile.revision != expected_revision:
            raise AppError(
                "REVISION_CONFLICT",
                "Customer profile was modified by another request",
                409,
                {"expected_revision": expected_revision, "current_revision": profile.revision},
            )

        before: dict = {}
        after: dict = {}

        if payload.fields is not None:
            current = dict(profile.fields or {})
            field_before: dict = {}
            field_after: dict = {}
            for name, edit in payload.fields.items():
                field_before[name] = current.get(name)
                current[name] = ProfileField(
                    value=edit.value,
                    status=edit.status,
                    origin=ORIGIN_HUMAN,
                    source_category=edit.source_category,
                    source_ref=edit.source_ref,
                    note=edit.note,
                    updated_by=LOCAL_ACTOR,
                    updated_at=_now(),
                ).model_dump(mode="json")
                field_after[name] = current[name]
            profile.fields = current
            before["fields"] = field_before
            after["fields"] = field_after

        if payload.risk_note is not None:
            before["risk_note"] = profile.risk_note
            profile.risk_note = payload.risk_note
            after["risk_note"] = profile.risk_note

        if payload.selected_candidate is not None:
            candidates = profile.entity_candidates or []
            labels = [item.get("label") for item in candidates if isinstance(item, dict)]
            if payload.selected_candidate not in labels:
                raise AppError(
                    "CANDIDATE_NOT_FOUND",
                    "Selected entity candidate is not among the recorded candidates",
                    400,
                    {"available": labels},
                )
            before["legal_name"] = (profile.fields or {}).get("legal_name")
            chosen = next(item for item in candidates if item.get("label") == payload.selected_candidate)
            fields = dict(profile.fields or {})
            fields["legal_name"] = ProfileField(
                value=chosen.get("label"),
                status="CONFIRMED",
                origin=ORIGIN_HUMAN,
                source_category=chosen.get("source_category"),
                source_ref=chosen.get("source_ref"),
                note="由用户在同名候选中选定。",
                updated_by=LOCAL_ACTOR,
                updated_at=_now(),
            ).model_dump(mode="json")
            profile.fields = fields
            after["legal_name"] = fields["legal_name"]
            self._sync_customer(profile, chosen)

        profile.revision = expected_revision + 1
        self.session.flush()
        self.audit.record(
            action="CUSTOMER_PROFILE_UPDATED",
            entity_type="customer_profile",
            entity_id=profile.id,
            inquiry_id=inquiry_id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            before=before,
            after=after,
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(profile)
        return self._to_read(profile)

    # -- risk signals ------------------------------------------------------

    def add_signal(self, inquiry_id: UUID, payload: RiskSignalCreate) -> RiskSignalRead:
        inquiry = self._require_inquiry(inquiry_id)
        profile = self._find_profile(inquiry_id) or self._create_empty(inquiry)
        signal = CustomerRiskSignal(
            profile_id=profile.id,
            category=payload.category,
            severity=payload.severity,
            summary=payload.summary,
            source_category=payload.source_category,
            source_ref=payload.source_ref,
            evidence_id=payload.evidence_id,
            origin=ORIGIN_HUMAN,
            acknowledgement="OPEN",
        )
        self.session.add(signal)
        if profile.risk_assessment != "SIGNALS_FOUND":
            profile.risk_assessment = "SIGNALS_FOUND"
        self.session.flush()
        self.audit.record(
            action="CUSTOMER_RISK_SIGNAL_ADDED",
            entity_type="customer_risk_signal",
            entity_id=signal.id,
            inquiry_id=inquiry_id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            after={"category": signal.category, "severity": signal.severity, "summary": signal.summary},
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(signal)
        return RiskSignalRead.model_validate(signal)

    def update_signal(self, inquiry_id: UUID, signal_id: UUID, payload: RiskSignalUpdate) -> RiskSignalRead:
        self._require_inquiry(inquiry_id)
        profile = self._find_profile(inquiry_id)
        signal = self.session.get(CustomerRiskSignal, signal_id)
        if profile is None or signal is None or signal.profile_id != profile.id:
            raise AppError("RISK_SIGNAL_NOT_FOUND", "Risk signal not found", 404, {"signal_id": str(signal_id)})
        before = {"acknowledgement": signal.acknowledgement}
        signal.acknowledgement = payload.acknowledgement
        signal.acknowledged_by = payload.acknowledged_by or LOCAL_ACTOR
        self.session.flush()
        self.audit.record(
            action="CUSTOMER_RISK_SIGNAL_UPDATED",
            entity_type="customer_risk_signal",
            entity_id=signal.id,
            inquiry_id=inquiry_id,
            actor_id=LOCAL_ACTOR,
            actor_type="HUMAN",
            before=before,
            after={"acknowledgement": signal.acknowledgement},
            request_id=self.request_id,
        )
        self.session.commit()
        self.session.refresh(signal)
        return RiskSignalRead.model_validate(signal)

    # -- helpers -----------------------------------------------------------

    def _sync_customer(self, profile: CustomerProfile, chosen: dict) -> None:
        """Mirror the confirmed entity onto `customers`, which until now only
        ever stored `legal_name`."""
        label = chosen.get("label")
        if not label:
            return
        customer = self.session.get(Customer, profile.customer_id) if profile.customer_id else None
        if customer is None:
            customer = self.session.scalar(select(Customer).where(Customer.legal_name == label))
        if customer is None:
            customer = Customer(legal_name=label)
            self.session.add(customer)
            self.session.flush()
        customer.legal_name = label
        if chosen.get("website"):
            customer.website = chosen["website"][:500]
        country = chosen.get("country")
        if country and len(country) == 2:
            customer.country_code = country.upper()
        customer.revision += 1
        profile.customer_id = customer.id
        inquiry = self.session.get(Inquiry, profile.inquiry_id)
        if inquiry is not None:
            inquiry.customer_id = customer.id

    def _create_empty(self, inquiry: Inquiry) -> CustomerProfile:
        profile = CustomerProfile(
            inquiry_id=inquiry.id,
            customer_id=inquiry.customer_id,
            fields={
                name: ProfileField(status="INSUFFICIENT_DATA", origin="AI").model_dump(mode="json")
                for name in PROFILE_FIELDS
            },
            risk_assessment="UNASSESSED",
            entity_candidates=[],
            entity_candidates_count=0,
        )
        self.session.add(profile)
        self.session.commit()
        self.session.refresh(profile)
        return profile

    def _find_profile(self, inquiry_id: UUID) -> CustomerProfile | None:
        return self.session.scalar(select(CustomerProfile).where(CustomerProfile.inquiry_id == inquiry_id))

    def _require_inquiry(self, inquiry_id: UUID) -> Inquiry:
        inquiry = self.session.get(Inquiry, inquiry_id)
        if inquiry is None:
            raise AppError("INQUIRY_NOT_FOUND", "Inquiry not found", 404, {"inquiry_id": str(inquiry_id)})
        return inquiry
