# config/pricing.py

# Historical R2 seed catalog (frozen; not read at runtime). Live prices are report_products.price -- standard
# reports are Rs99 since migration c5e1d7a9b2f4.
PRODUCT_PRICES = {
    "marriage_report": 51,
    "career_report": 51,
    "love_relationship_report": 51,
    "foreign_travel_report": 51,
    "government_job_report": 51,
    "sadhesati_report": 51,
    "financial_report": 51,
    "startup_suggestion_report": 51,
    "love_marriage_report": 51,
    "business_report": 51,
    "legal_disputes_report": 51,
    "gemstone_consultation": 51,
    "children_parenting_report": 51,
    "delay_in_marriage_report": 51,
    "financial_stability_report": 51,
    "jupiter_transit_report": 51,
    "lifestyle_analysis_report": 51,
    "love_disappointment_report": 51,
    "problem_in_marriage_report": 51,
    "mood_mental_health_report": 51,
    "property_report": 51,
    "saturn_transit_report": 51,
    "second_marriage_report": 51,
    "divorce_possibility_report": 51,
    "relationship_future_report": 199,
    "spouse_nature_report": 51,
    # PH27 -- seeded at Rs99 (its live, one-time price) by migration d7a3c9e1f2b4.
    "personalized_horoscope_2027": 99,
    # Baby Janam Kundali -- seeded at Rs499 by migration b7d2e4f9c1a3.
    "baby_janam_kundali_report": 499,
    # Lal Kitab Kundli -- seeded at Rs199 by migration e5b8d3a1c7f2.
    "lal_kitab_report": 199,
    # Lal Kitab Varshphal 2027 -- seeded at Rs99 by migration f6c9e2b4d8a1.
    "lal_kitab_varshphal_2027": 99,
    # Best Baby Delivery Date & Time (mother's chart) -- seeded at Rs199 by migration d1e7a3c9b5f2.
    "baby_delivery_date_report": 199,
    # Vehicle purchase muhurat by the buyer's Kundali -- seeded at Rs99 by migration e4b8c2d6f1a3.
    "vehicle_purchase_muhurat_report": 99,
    # Property purchase + registry muhurat by the buyer's Kundali -- seeded at Rs99 by migration f7a1c3e5b9d2.
    "property_purchase_muhurat_report": 99,
    # Personal Mahadasha/Antardasha phase report -- seeded at Rs99 by migration c5d9f2a7e1b4.
    "dasha_phase_report": 99,
    # Add more here...
}
