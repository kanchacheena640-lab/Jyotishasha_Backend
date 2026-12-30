"""USD pricing for non-India website visitors (geo pricing v1, Dec 2026).

The registry (ReportProduct.price) stays the single INR source of truth.
A USD charge is derived from that INR price through one fixed tier table
(owner-approved 2026-12-17), so no product needs a second price column.
The frontend mirrors this table in lib/geoPricing.ts -- keep both equal.

USD orders are only created when USD_CHECKOUT_ENABLED=true (turn it on
after Razorpay International Payments is active on the account). Until
then every order is INR whatever the client asks for.
"""
import os
from typing import Optional, Tuple

INR = "INR"
USD = "USD"

# INR registry price (rupees) -> USD price (whole dollars).
USD_PRICE_BY_INR = {
    51: 5,
    99: 9,
    101: 9,
    199: 12,
    499: 19,
    2100: 49,
    4999: 99,
}

# Products whose USD price is not the tier of their INR price.
# Rs499 quick call = $12 (owner decision 2026-12-18), not the Rs499 report tier $19.
USD_PRICE_BY_SLUG = {
    "consultation_quick_call": 12,
}


def usd_checkout_enabled() -> bool:
    return os.getenv("USD_CHECKOUT_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")


def usd_price_for_inr(inr_price: Optional[int]) -> Optional[int]:
    if inr_price is None:
        return None
    return USD_PRICE_BY_INR.get(int(inr_price))


def resolve_charge(product, requested_currency) -> Tuple[str, int]:
    """(currency, amount in minor units) for a new order of `product`.

    USD only when asked for, enabled, and the product's INR price has a
    USD tier; every other case falls back to the registry INR price.
    """
    inr_minor = int(product.price) * 100
    if str(requested_currency or "").strip().upper() != USD:
        return INR, inr_minor
    if not usd_checkout_enabled():
        return INR, inr_minor
    if (getattr(product, "currency", INR) or INR) != INR:
        return INR, inr_minor
    usd = USD_PRICE_BY_SLUG.get(getattr(product, "report_slug", None)) or usd_price_for_inr(product.price)
    if usd is None:
        return INR, inr_minor
    return USD, usd * 100


def currency_symbol(currency: Optional[str]) -> str:
    return "$" if (currency or INR).upper() == USD else "₹"
