# modules/payments/order_service.py

"""
OrderService -- the business-logic home for "a report purchase was
paid for," outside of app.py's inline handling. This is what
PaymentService delegates to for PaymentPurpose.REPORT_PURCHASE, per
this phase's "PaymentService -> OrderService / SubscriptionService"
separation of concerns.

create_paid_report_order() reproduces EXACTLY what app.py's /webhook
route does today: build an Order with status="PAID" from the same
field set (name/email/phone/product/dob/tob/pob/language/latitude/
longitude/partner), commit it, then dispatch report generation via
Celery or a background thread depending on app_config.USE_CELERY --
same table, same status value, same dispatch mechanism, same
tasks.generate_and_send_report function.

Phase 2 wires app.py's /webhook route to call this directly (bypassing
PaymentService.process_payment()'s verification gate for now -- see
that route's own comment and this phase's output notes for exactly
why: the current Website client sends none of Razorpay's verification
fields to this endpoint, so enforcing verification there today would
reject every legitimate purchase). Nothing in tasks.py,
pdf_generator_weasy.py, or email_utils.py is touched, reimplemented,
or duplicated here -- this only reproduces the order-creation-and-
dispatch step that used to live inline in app.py, not the report
generation pipeline itself.

Payment Hardening Phase 5 (Safe Retry Policy) adds two things, both
additive:
    - ReportDispatchError, raised by create_paid_report_order() instead
      of letting a bare dispatch exception propagate, so the caller
      (PaymentService) learns the order_id that WAS already committed
      even though dispatch failed afterward -- without this, a later
      retry would have no safe way to know an Order already exists for
      that payment and would risk creating a second one.
    - redispatch_report_generation(order_id), which re-triggers
      generation for an EXISTING, already-paid Order. It never creates
      an Order and never re-runs payment verification -- it is only
      ever called by PaymentService for a payment that was already
      verified and whose Order was already created, when that Order's
      report_stage shows the pipeline never reached "Ready".
"""

from __future__ import annotations

import math
import threading
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, Optional

from extensions import db
from models import Order
from modules.payments.report_product_registry import ReportProduct


class OrderValidationError(ValueError):
    """
    Paid Report Platform v1.0 -- R3. Raised by create_pending_order()
    for a missing/unknown/inactive report_slug, or a missing required
    report input, ALWAYS before any Order is added to the session --
    see create_pending_order()'s own docstring: validation runs
    entirely before db.session.add(), so a rejection here never leaves
    a partial row and never needs a rollback (nothing was ever
    staged). A ValueError subclass (not a bare ValueError) so a future
    caller can distinguish "this payload was invalid" from any other
    ValueError, while every existing catch-ValueError call site keeps
    working unchanged.
    """


class ReportDispatchError(Exception):
    """
    Raised by create_paid_report_order() when the Order was committed
    successfully but dispatching report generation failed. Carries
    order_id so the caller can record it even though the overall call
    failed -- the one piece of information a later safe retry needs to
    resume the SAME order instead of creating a duplicate.
    """

    def __init__(self, order_id: int, original_exception: Exception):
        self.order_id = order_id
        self.original_exception = original_exception
        super().__init__(f"Order {order_id} was created, but dispatch failed: {original_exception}")


# ---------------------------------------------------------------------
# Paid Report Platform v1.0 -- R3. The exact, currently-proven required-
# input sets for each generator -- derived directly from the real, live
# code that already enforces or depends on them, never invented:
#
#   - jyotishasha-frontend/components/reports/ReportCheckout.tsx::
#     handleSubmit() (the live purchase gate for every standard-report
#     product) rejects the purchase attempt unless name/email/phone/
#     dob/tob/pob/latitude/longitude are all present.
#   - tasks.py::_generate_and_send_report_core() bracket-accesses
#     order["name"]/["dob"]/["tob"]/["pob"]/["email"] (crashes if
#     missing); latitude/longitude have a silent Delhi fallback there,
#     but the live customer-facing form already requires real values --
#     this preserves that stricter, existing customer contract rather
#     than the looser one a crash-avoidance-only reading of tasks.py
#     would suggest.
# ---------------------------------------------------------------------
STANDARD_REQUIRED_FIELDS = (
    "name", "email", "phone", "dob", "tob", "pob", "latitude", "longitude",
)

# jyotishasha-frontend/app/[locale]/love/report/relationship_future_report/
# RelationshipFutureReportForm.tsx's own entire component state has NO
# phone field for either person at all -- confirmed absent, not merely
# optional -- so phone is deliberately NOT required here, unlike every
# standard report. Boy-side fields mirror that live form's own required
# inputs (name/email/dob/tob/pob/latitude/longitude) exactly.
#
# modules/love/love_data_collector.py::collect_love_report_data() hard-
# raises LoveCollectorError for a missing user name/dob/tob or lat/lng;
# modules/love/love_premium_task.py itself hard-raises RuntimeError for
# a missing/falsy partner_payload. Partner-side pob is required here to
# match that same live form's own contract (it collects pob for both
# people identically) even though collect_love_report_data()'s own
# narrower internal check only hard-requires partner name+dob --
# under-requiring here would let an Order through that the live form
# itself would never have allowed to reach payment in the first place.
LOVE_PREMIUM_PRODUCT_SLUG = "relationship_future_report"
LOVE_PREMIUM_GENERATOR = "love_premium_v1"

# P0.3 -- Focused Reports ₹51 Payment Bridge. Two generator values (not
# one) because the branch below selects required-field/coordinate-
# validation shape purely from `generator` -- exactly the existing
# mechanism for LOVE_PREMIUM_GENERATOR -- and 54 SELF vs. 9 DUAL focused
# products need different shapes. FOCUSED_DUAL_GENERATOR reuses the
# LOVE_PREMIUM_* required-field sets and _validate_birth_coordinates()
# verbatim below (same dual contract already proven for
# relationship_future_report); FOCUSED_GENERATOR reuses
# STANDARD_REQUIRED_FIELDS. Both route to the same dispatch entry point
# (modules/payments/report_generation_dispatcher.py) -- no new Celery
# task is introduced.
FOCUSED_GENERATOR = "focused_v1"
# Rs51 Personal Numerology Report: DOB-only, no birth time/place.
NUMEROLOGY_GENERATOR = "numerology_v1"
NUMEROLOGY_REQUIRED_FIELDS = ("name", "email", "phone", "dob")
# Paid astrologer consultation booking (modules/consultation/booking.py).
CONSULTATION_GENERATOR = "consultation_v1"
CONSULTATION_REQUIRED_FIELDS = ("name", "email", "phone", "dob")
FOCUSED_DUAL_GENERATOR = "focused_dual_v1"
# standard_v1 product whose generator needs a valid birth time and place.
PERSONALIZED_HOROSCOPE_2027_SLUG = "personalized_horoscope_2027"
# Baby Janam Kundali (standard_v1 with its own evidence): birth time/place required, age 0-5 years.
BABY_JANAM_KUNDALI_SLUG = "baby_janam_kundali_report"
# Lal Kitab (standard_v1 with its own evidence): planet signs need birth time + place.
LAL_KITAB_SLUG = "lal_kitab_report"
LAL_KITAB_VARSHPHAL_SLUG = "lal_kitab_varshphal_2027"
# Baby delivery date report: the order holds the MOTHER's birth details (time + place required).
BABY_DELIVERY_DATE_SLUG = "baby_delivery_date_report"
MOTHER_MIN_AGE_DAYS = 14 * 365
# Personal purchase muhurat (vehicle): Tara/Chandra bal + lagna need the buyer's birth time + place.
DASHA_PHASE_SLUG = "dasha_phase_report"  # dasha dates and houses need the exact birth time + place
PERSONAL_MUHURAT_SLUGS = ("vehicle_purchase_muhurat_report", "property_purchase_muhurat_report")
BABY_MAX_AGE_DAYS = 5 * 366
LOVE_PREMIUM_PRIMARY_REQUIRED_FIELDS = (
    "name", "email", "dob", "tob", "pob", "latitude", "longitude",
)
LOVE_PREMIUM_PARTNER_REQUIRED_FIELDS = (
    "name", "dob", "tob", "pob", "latitude", "longitude",
)


def _has_value(value: Any) -> bool:
    """True unless `value` is None or an empty/whitespace-only string --
    NEVER treats a legitimate falsy-but-real value (e.g. latitude=0 at
    the equator, longitude=0 at the prime meridian, both real, valid
    coordinates) as missing. A naive `if not value` would incorrectly
    reject exactly those two real cases."""
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    return True


# Order column widths (models.Order): a longer value would fail the INSERT, after the payment was claimed.
_ORDER_TEXT_LIMITS = {"name": 50, "email": 120, "phone": 20, "pob": 100}


def _missing_fields(payload: Dict[str, Any], required_fields) -> list:
    return [f for f in required_fields if not _has_value(payload.get(f) if isinstance(payload, dict) else None)]


def _validate_dob(value: Any, field: str) -> None:
    """Require a real YYYY-MM-DD calendar date; preserve the original string."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise OrderValidationError(f"{field} must be a valid YYYY-MM-DD calendar date.")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise OrderValidationError(f"{field} must be a valid YYYY-MM-DD calendar date.") from exc


def _validate_tob(value: Any, field: str) -> None:
    """Require a 24-hour HH:MM time -- exactly what report generation parses
    (full_kundali_api.calculate_full_kundali: "%Y-%m-%d %H:%M")."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}", value):
        raise OrderValidationError(f"{field} must be a valid 24-hour HH:MM time.")
    try:
        datetime.strptime(value, "%H:%M")
    except ValueError as exc:
        raise OrderValidationError(f"{field} must be a valid 24-hour HH:MM time.") from exc


def _coordinate_number(value: Any, bound: float) -> Optional[float]:
    """The numeric value of a birth coordinate, or None if it is not one:
    accepts a number or a numeric string, never a bool, and only a FINITE
    value within +/-bound. Presentation-agnostic and side-effect free -- it
    never changes what is stored (coordinates are still persisted verbatim)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and abs(number) <= bound else None


def _validate_birth_coordinates(source: Any, prefix: str = "") -> None:
    """A paid relationship order must carry real birth-place coordinates for
    the person it names (Q5.9). A single coordinate equal to 0 is a real
    place (lat 0 / lon 30), but the PAIR (0, 0) is the order form's "no place
    was picked" default (Null Island), never a birthplace -- a report computed
    from it would silently be wrong, so it is rejected here, BEFORE any
    Order row or Razorpay order exists."""
    lat = _coordinate_number(source.get("latitude") if isinstance(source, dict) else None, 90)
    lng = _coordinate_number(source.get("longitude") if isinstance(source, dict) else None, 180)
    if lat is None or lng is None:
        raise OrderValidationError(
            f"{prefix}latitude/longitude must be valid birth-place coordinates "
            "(latitude -90..90, longitude -180..180). Please select the birth place from the suggestions."
        )
    if lat == 0 and lng == 0:
        raise OrderValidationError(
            f"{prefix}latitude/longitude (0, 0) is not a valid birth place. "
            "Please select the birth place from the suggestions."
        )


def validate_report_order_fields(product: ReportProduct, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Required order fields for `product`'s generator; returns the partner payload to store.

    Shared by create_pending_order() (website) and OrderService.validate_paid_report_order() (Google Play,
    run before the purchase token is claimed) so both paths enforce the same rules. Raises
    OrderValidationError; never touches the database.
    """
    partner_payload: Optional[Dict[str, Any]] = None
    if product.generator in (LOVE_PREMIUM_GENERATOR, FOCUSED_DUAL_GENERATOR):
        # P0.3 -- focused_dual_v1 (9 relationship-family focused products)
        # shares this branch verbatim with love_premium_v1: same primary/
        # partner required-field sets, same _validate_birth_coordinates()
        # calls, same error-message shape. Nothing below was changed to
        # accommodate it.
        missing = _missing_fields(payload, LOVE_PREMIUM_PRIMARY_REQUIRED_FIELDS)
        if missing:
            raise OrderValidationError(f"Missing required field(s): {', '.join(missing)}")
        _validate_dob(payload.get("dob"), "dob")
        if product.generator == FOCUSED_DUAL_GENERATOR:
            _validate_tob(payload.get("tob"), "tob")
        _validate_birth_coordinates(payload)

        partner_payload = payload.get("partner")
        if not isinstance(partner_payload, dict) or not partner_payload:
            raise OrderValidationError("partner details are required for this report.")
        partner_missing = _missing_fields(partner_payload, LOVE_PREMIUM_PARTNER_REQUIRED_FIELDS)
        if partner_missing:
            raise OrderValidationError(
                f"Missing required partner field(s): {', '.join('partner.' + f for f in partner_missing)}"
            )
        _validate_dob(partner_payload.get("dob"), "partner.dob")
        if product.generator == FOCUSED_DUAL_GENERATOR:
            _validate_tob(partner_payload.get("tob"), "partner.tob")
        # The paid contract above already REQUIRES the partner's full birth data
        # (tob/pob/latitude/longitude), so its coordinates are enforced the same way.
        # DOB-only partner analysis is a separate, unpaid/internal capability
        # (modules/love/love_data_collector.py) and is not affected.
        _validate_birth_coordinates(partner_payload, "partner.")
    elif product.generator == CONSULTATION_GENERATOR:
        missing = _missing_fields(payload, CONSULTATION_REQUIRED_FIELDS)
        if missing:
            raise OrderValidationError(f"Missing required field(s): {', '.join(missing)}")
        _validate_dob(payload.get("dob"), "dob")
        if date.fromisoformat(payload["dob"]) > date.today():
            raise OrderValidationError("dob cannot be in the future.")
        if _has_value(payload.get("tob")):
            _validate_tob(payload.get("tob"), "tob")
        if payload.get("language", "en") not in ("en", "hi"):
            raise OrderValidationError("language must be 'en' or 'hi'.")
        for field, limit in _ORDER_TEXT_LIMITS.items():
            value = payload.get(field)
            if isinstance(value, str) and len(value) > limit:
                raise OrderValidationError(f"{field} must be at most {limit} characters.")
        from modules.consultation.booking import validate_booking
        try:
            partner_payload = validate_booking(product.report_slug, payload)
        except ValueError as exc:
            raise OrderValidationError(str(exc)) from exc
    elif product.generator == NUMEROLOGY_GENERATOR:
        missing = _missing_fields(payload, NUMEROLOGY_REQUIRED_FIELDS)
        if missing:
            raise OrderValidationError(f"Missing required field(s): {', '.join(missing)}")
        _validate_dob(payload.get("dob"), "dob")
        if date.fromisoformat(payload["dob"]) > date.today():
            raise OrderValidationError("dob cannot be in the future.")
        if payload.get("language", "en") not in ("en", "hi"):
            raise OrderValidationError("language must be 'en' or 'hi'.")
        # Report topic (from the landing page). Stored in partner_payload: this product has no partner.
        from modules.numerology_report.topics import FOCUS
        from modules.numerology_report.couple import COUPLE_FOCUS, COUPLE_SLUG
        if product.report_slug == COUPLE_SLUG:
            # Rs101 couple report: partner name + DOB only (no birth time/place).
            partner = payload.get("partner")
            if not isinstance(partner, dict):
                raise OrderValidationError("partner details are required for this report.")
            partner_missing = _missing_fields(partner, ("name", "dob"))
            if partner_missing:
                raise OrderValidationError(
                    f"Missing required partner field(s): {', '.join('partner.' + f for f in partner_missing)}")
            _validate_dob(partner.get("dob"), "partner.dob")
            if date.fromisoformat(partner["dob"]) > date.today():
                raise OrderValidationError("partner.dob cannot be in the future.")
            partner_name = str(partner["name"]).strip()
            if len(partner_name) > _ORDER_TEXT_LIMITS["name"]:
                raise OrderValidationError("partner.name is too long.")
            partner_payload = {"focus": COUPLE_FOCUS, "partner": {"name": partner_name, "dob": partner["dob"]}}
        else:
            focus = payload.get("focus") or "general"
            if focus not in FOCUS or focus == COUPLE_FOCUS:
                raise OrderValidationError(
                    f"focus must be one of: {', '.join(f for f in FOCUS if f != COUPLE_FOCUS)}.")
            partner_payload = {"focus": focus}
    elif product.generator == FOCUSED_GENERATOR:
        # P0.3 -- focused_v1 (54 SELF focused products). Same required-field
        # set as every standard report (STANDARD_REQUIRED_FIELDS, unchanged),
        # PLUS a birth-coordinate check the standard_v1 branch below has never
        # enforced at this layer -- a deliberate, additive safety choice for
        # this new product family only; standard_v1's own existing behavior
        # (final `else` below) is left byte-for-byte unchanged.
        missing = _missing_fields(payload, STANDARD_REQUIRED_FIELDS)
        if missing:
            raise OrderValidationError(f"Missing required field(s): {', '.join(missing)}")
        _validate_dob(payload.get("dob"), "dob")
        _validate_tob(payload.get("tob"), "tob")
        _validate_birth_coordinates(payload)
        candidate_partner = payload.get("partner")
        if isinstance(candidate_partner, dict):
            partner_payload = candidate_partner
            if "dob" in partner_payload:
                _validate_dob(partner_payload.get("dob"), "partner.dob")
    else:
        missing = _missing_fields(payload, STANDARD_REQUIRED_FIELDS)
        if missing:
            raise OrderValidationError(f"Missing required field(s): {', '.join(missing)}")
        _validate_dob(payload.get("dob"), "dob")
        if getattr(product, "report_slug", None) == BABY_JANAM_KUNDALI_SLUG:
            # Nakshatra pada, Gand Mool and sanskar dates need the exact birth
            # moment and place; the report is for children up to 5 years.
            _validate_tob(payload.get("tob"), "tob")
            _validate_birth_coordinates(payload)
            age_days = (date.today() - date.fromisoformat(payload["dob"])).days
            if age_days < 0:
                raise OrderValidationError("dob cannot be in the future.")
            if age_days > BABY_MAX_AGE_DAYS:
                raise OrderValidationError("This report is for children up to 5 years old.")
        if getattr(product, "report_slug", None) == BABY_DELIVERY_DATE_SLUG:
            _validate_tob(payload.get("tob"), "tob")
            _validate_birth_coordinates(payload)
            if (date.today() - date.fromisoformat(payload["dob"])).days < MOTHER_MIN_AGE_DAYS:
                raise OrderValidationError("Please enter the mother's date of birth.")
        if getattr(product, "report_slug", None) in PERSONAL_MUHURAT_SLUGS:
            _validate_tob(payload.get("tob"), "tob")
            _validate_birth_coordinates(payload)
        if getattr(product, "report_slug", None) in (PERSONALIZED_HOROSCOPE_2027_SLUG, LAL_KITAB_SLUG, LAL_KITAB_VARSHPHAL_SLUG, DASHA_PHASE_SLUG):
            # Lagna and Moon sign depend on the exact birth time and place:
            # reject an unusable one before payment, not after.
            _validate_tob(payload.get("tob"), "tob")
            _validate_birth_coordinates(payload)
        # Not required for a standard report, but stored verbatim
        # if a caller happens to send one -- never invented, never
        # rejected either way. Matches create_paid_report_order()'s
        # own existing partner_payload handling exactly.
        candidate_partner = payload.get("partner")
        if isinstance(candidate_partner, dict):
            partner_payload = candidate_partner
            if "dob" in partner_payload:
                _validate_dob(partner_payload.get("dob"), "partner.dob")
        if getattr(product, "report_slug", None) == BABY_DELIVERY_DATE_SLUG:
            # Optional delivery month ("YYYY-MM"). Stored in partner_payload: this product has no partner.
            from modules.payments.delivery_date_evidence import parse_delivery_month
            try:
                month = parse_delivery_month(payload.get("delivery_month"))
            except ValueError as exc:
                raise OrderValidationError(str(exc)) from exc
            partner_payload = {"delivery_month": month} if month else None
    return partner_payload


@dataclass
class CreatedReportOrder:
    order_id: int
    status: str
    report_stage: str
    dispatched: bool
    task_id: Optional[str] = None  # populated only in Celery (USE_CELERY=True) mode


class OrderService:
    @staticmethod
    def resolve_paid_report_product(raw_slug: Any) -> ReportProduct:
        """Resolve an active report from the backend registry before paid creation."""
        if not isinstance(raw_slug, str) or not raw_slug.strip():
            raise OrderValidationError("product is required.")
        report_slug = raw_slug.strip().lower()
        product = ReportProduct.query.get(report_slug)
        if product is None:
            raise OrderValidationError(f"Unknown report product: {report_slug!r}")
        if not product.active:
            raise OrderValidationError(f"Report product is not currently available: {report_slug!r}")
        return product

    # -------------------------------------------------------------
    # Paid Report Platform v1.0 -- R3 (Pre-Payment Order Service).
    # create_pending_order() and mark_paid_and_dispatch() below are
    # NEW and are not called from anywhere yet (no route, no
    # PaymentService wiring) -- create_paid_report_order() and
    # redispatch_report_generation() further down are the EXISTING,
    # completely unmodified, still-live methods every real payment
    # goes through today.
    # -------------------------------------------------------------
    def create_pending_order(self, payload: Dict[str, Any]) -> Order:
        """
        Paid Report Platform v1.0 -- R3. Persists a COMPLETE report
        Order BEFORE any payment is attempted (the future R6 caller:
        the order-creation route, before it ever calls Razorpay).

        Non-negotiable rule this method exists to enforce: no
        incomplete paid-report Order may be created. Every required
        input for the resolved product's own generator is validated
        BEFORE this method ever calls db.session.add() -- a rejection
        (OrderValidationError) therefore never leaves a partial row
        and never requires a rollback, since nothing was ever staged
        in the session in the first place.

        report_slug is resolved through the ReportProduct registry
        (R2) -- an unknown or inactive product is rejected before any
        other validation runs. The value ultimately written to
        Order.product is ALWAYS the registry's own canonical
        report_slug (normalized: stripped + lowercased, the exact same
        normalization app.py::create_razorpay_order() already applies
        to a product slug today) -- never whatever raw casing/
        whitespace the caller happened to send, and never something a
        later step (payment data, a retry, anything else) can change
        after this call returns.

        Required fields are validated directly against the two real,
        already-proven sets this module now documents (STANDARD_
        REQUIRED_FIELDS / LOVE_PREMIUM_PRIMARY_REQUIRED_FIELDS /
        LOVE_PREMIUM_PARTNER_REQUIRED_FIELDS) -- selected by the
        resolved product's own `generator` column, never by re-deriving
        or guessing from the payload itself. This deliberately does
        NOT read/enforce ReportProduct.required_input_schema (still
        NULL for every product as of R2) -- direct validation against
        proven existing requirements is what this phase asks for; a
        schema-driven version is a future phase, once that column has
        a real, defined format.

        No field is normalized beyond the report_slug lookup itself --
        name/email/phone/dob/tob/pob/latitude/longitude/partner are
        persisted exactly as received, matching create_paid_report_
        order()'s own existing, unmodified behavior (verbatim storage,
        no reformatting) -- DOB/TOB/POB semantics are never altered.

        Raises OrderValidationError (never creates a row) for: a
        missing report_slug/product, an unknown product, an inactive
        product, any missing required field for that product's
        generator, or (love_premium_v1 / focused_v1 / focused_dual_v1
        only -- P0.3; standard_v1 unchanged) unusable / (0, 0) birth
        coordinates for the primary person and, where applicable, the
        partner.
        """
        raw_slug = payload.get("report_slug") or payload.get("product")
        if not _has_value(raw_slug) or not isinstance(raw_slug, str):
            raise OrderValidationError("report_slug (or product) is required.")
        report_slug = raw_slug.strip().lower()
        if not report_slug:
            raise OrderValidationError("report_slug (or product) is required.")

        product = ReportProduct.query.get(report_slug)
        if product is None:
            raise OrderValidationError(f"Unknown report product: {report_slug!r}")
        if not product.active:
            raise OrderValidationError(f"Report product is not currently available: {report_slug!r}")

        partner_payload = validate_report_order_fields(product, payload)

        # Geo pricing v1: INR by default; USD only when the client asks for
        # it AND USD checkout is enabled AND the product has a USD tier.
        from modules.payments.geo_pricing import resolve_charge
        charge_currency, charge_minor = resolve_charge(product, payload.get("currency"))

        order = Order(
            name=payload.get("name"),
            email=payload.get("email"),
            phone=payload.get("phone"),
            product=report_slug,
            dob=payload.get("dob"),
            tob=payload.get("tob"),
            pob=payload.get("pob"),
            language=payload.get("language", "en"),
            status="PENDING",
            payment_status="CREATED",
            report_stage="Pending",
            latitude=payload.get("latitude"),
            longitude=payload.get("longitude"),
            partner_payload=partner_payload,
            # Paid Report Platform v1.0 -- R4. Immutable price snapshot,
            # in paise, from the registry's OWN rupee price at the
            # moment this Order is created -- never recomputed or
            # trusted from any later payment payload. See models.py's
            # own column docstring / migration 0518660f81fc.
            amount_paise=charge_minor,
            currency=charge_currency,
        )
        db.session.add(order)
        db.session.commit()
        return order

    def mark_paid_and_dispatch(self, order_id: int):
        """
        FUTURE BOUNDARY -- Paid Report Platform v1.0 R4 (Payment
        Finalization Service). Deliberately NOT implemented in R3.

        This method name/signature is reserved so R4 has a stable,
        already-agreed place to put "flip an existing pending Order to
        PAID and dispatch generation exactly once" -- but its actual
        body requires the atomic conditional-UPDATE semantics
        (PAYMENT_PENDING -> PAID, then Pending -> Queued, each its own
        compare-and-swap) that R4's own payment-finalization design
        owns. Implementing it now would mean guessing that design
        rather than being told it -- R3's own instructions are
        explicit that this must not happen.

        Raises NotImplementedError unconditionally. Not called from
        anywhere in R3 (no route, no PaymentService wiring) -- this
        method existing does not change any current live payment
        behavior in any way.
        """
        raise NotImplementedError(
            "OrderService.mark_paid_and_dispatch() is a reserved R4 (Payment "
            "Finalization) boundary -- not implemented until that phase."
        )

    def validate_paid_report_order(self, order_payload: Dict[str, Any],
                                   registry_product: Optional[ReportProduct] = None) -> ReportProduct:
        """Every check create_paid_report_order() makes before it inserts the Order.

        PaymentService runs this BEFORE claiming a Google Play purchase token: a rejection there leaves the
        token unclaimed, while the same rejection after the claim would leave a paid purchase that can never
        become a report. Focused reports get the same generator rules as the website (validate_report_order_fields);
        standard and relationship reports keep their existing, looser rules so purchases from older app
        versions are never newly refused.
        """
        if not all([order_payload.get("name"), order_payload.get("email"), order_payload.get("product")]):
            raise ValueError("name, email, and product are required to create a report order.")
        for field, limit in _ORDER_TEXT_LIMITS.items():
            value = order_payload.get(field)
            if isinstance(value, str) and len(value) > limit:
                raise OrderValidationError(f"{field} must be at most {limit} characters.")
        product = registry_product or self.resolve_paid_report_product(order_payload.get("product"))
        if getattr(product, "generator", None) in (FOCUSED_GENERATOR, FOCUSED_DUAL_GENERATOR):
            validate_report_order_fields(product, order_payload)
            return product
        _validate_dob(order_payload.get("dob"), "dob")
        partner = order_payload.get("partner")
        if product.report_slug == LOVE_PREMIUM_PRODUCT_SLUG:
            if not isinstance(partner, dict):
                raise OrderValidationError("partner details are required for this report.")
            _validate_dob(partner.get("dob"), "partner.dob")
        elif isinstance(partner, dict) and "dob" in partner:
            _validate_dob(partner.get("dob"), "partner.dob")
        return product

    def create_paid_report_order(self, order_payload: Dict[str, Any],
                                 amount_paise: Optional[int] = None) -> CreatedReportOrder:
        """
        order_payload carries exactly the fields app.py's /webhook
        already reads from the client today. Required: name, email,
        product -- the same requirement app.py enforces before this
        point would be reached.
        """
        name = order_payload.get("name")
        email = order_payload.get("email")
        registry_product = self.validate_paid_report_order(order_payload)
        product = registry_product.report_slug

        order = Order(
            name=name,
            email=email,
            phone=order_payload.get("phone"),
            product=product,
            # A verified Google Play purchase passes what Google charged for its product
            # (config.google_play_report_products.PLAY_PRODUCT_AMOUNT_PAISE); otherwise the registry price.
            amount_paise=amount_paise if amount_paise is not None else registry_product.price * 100,
            dob=order_payload.get("dob"),
            tob=order_payload.get("tob"),
            pob=order_payload.get("pob"),
            language=order_payload.get("language", "en"),
            status="PAID",
            latitude=order_payload.get("latitude"),
            longitude=order_payload.get("longitude"),
            partner_payload=order_payload.get("partner"),
        )
        db.session.add(order)
        db.session.commit()

        try:
            task_id = self._dispatch_report_generation(order.id)
        except Exception as exc:
            raise ReportDispatchError(order.id, exc) from exc

        return CreatedReportOrder(
            order_id=order.id,
            status=order.status,
            report_stage=order.report_stage,
            dispatched=True,
            task_id=task_id,
        )

    def redispatch_report_generation(self, order_id: int) -> CreatedReportOrder:
        """
        Re-trigger report generation for an EXISTING, already-paid
        Order -- used only for safe retries (Payment Hardening Phase
        5). Never creates a new Order and never touches payment
        verification; callers (PaymentService) are responsible for
        only invoking this when the payment was already verified and
        this exact order_id was already created by a prior call to
        create_paid_report_order().
        """
        order = Order.query.get(order_id)
        if order is None:
            raise ValueError(f"No Order found with id={order_id}")

        task_id = self._dispatch_report_generation(order_id)

        return CreatedReportOrder(
            order_id=order.id,
            status=order.status,
            report_stage=order.report_stage,
            dispatched=True,
            task_id=task_id,
        )

    def _dispatch_report_generation(self, order_id: int) -> Optional[str]:
        from app_config import USE_CELERY
        from tasks import generate_and_send_report

        if USE_CELERY:
            task = generate_and_send_report.delay(order_id)
            return task.id
        else:
            threading.Thread(
                target=generate_and_send_report, args=(order_id,), daemon=True,
            ).start()
            return None
