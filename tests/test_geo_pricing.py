import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from modules.payments.geo_pricing import (
    USD_PRICE_BY_INR, currency_symbol, resolve_charge, usd_price_for_inr,
)


def product(price, currency="INR"):
    return SimpleNamespace(price=price, currency=currency)


class GeoPricingTest(unittest.TestCase):
    def test_owner_approved_tiers(self):
        self.assertEqual(USD_PRICE_BY_INR, {51: 5, 99: 9, 101: 9, 199: 12, 499: 19, 2100: 49, 4999: 99})
        self.assertIsNone(usd_price_for_inr(777))

    @patch.dict(os.environ, {"USD_CHECKOUT_ENABLED": "true"})
    def test_usd_when_enabled_and_asked(self):
        self.assertEqual(resolve_charge(product(499), "usd"), ("USD", 1900))
        self.assertEqual(resolve_charge(product(4999), "USD"), ("USD", 9900))

    @patch.dict(os.environ, {"USD_CHECKOUT_ENABLED": "true"})
    def test_inr_fallbacks(self):
        self.assertEqual(resolve_charge(product(499), None), ("INR", 49900))
        self.assertEqual(resolve_charge(product(499), "EUR"), ("INR", 49900))
        self.assertEqual(resolve_charge(product(777), "USD"), ("INR", 77700))  # no tier

    @patch.dict(os.environ, {"USD_CHECKOUT_ENABLED": ""})
    def test_switch_off_always_inr(self):
        self.assertEqual(resolve_charge(product(51), "USD"), ("INR", 5100))

    def test_symbol(self):
        self.assertEqual(currency_symbol("USD"), "$")
        self.assertEqual(currency_symbol(None), "₹")


if __name__ == "__main__":
    unittest.main()
