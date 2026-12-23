"""
Which paid report goes with an Ask Now answer.

The answer already carries one concern category (chat_engine). This maps it
to one report slug; the app shows that report, with a sample, below the
answer. Older app builds ignore the extra field.

Health questions get the dasha report, never a health or "problem" report:
worry must not be used to sell. Marital conflict gets the report about
understanding the problem, never the divorce one.
"""

DEFAULT_REPORT = "dasha_phase_report"

_REPORT_BY_CATEGORY = {
    "Love & Relationship": "love_relationship_report",
    "Breakup": "love_disappointment_report",
    "Marriage / Marriage Delay": "marriage_report",
    "Marital Conflict / Divorce": "problem_in_marriage_report",
    "Job & Career": "career_report",
    "Business": "business_report",
    "Money / Debt": "financial_report",
    "Property": "property_report",
    "Childbirth / Children": "children_parenting_report",
    "Education / Foreign Career & Settlement": "foreign_travel_report",
}


def suggested_report(concern_category):
    """A report slug, or None when the question was not classified (which
    includes every answer that failed)."""
    if not concern_category:
        return None
    return _REPORT_BY_CATEGORY.get(concern_category, DEFAULT_REPORT)
