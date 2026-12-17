"""Festival calendar by place / time zone, checked against Drik Panchang 2027
(Delhi, New York and San Jose pages, read 17-12-2026)."""
from services.festivals.festival_calendar import festival_calendar

DRIK_2027 = {
    "india": ((28.6139, 77.2090, "Asia/Kolkata"), {
        "makar_sankranti": "2027-01-15", "maha_shivaratri": "2027-03-06", "holika_dahan": "2027-03-21",
        "ram_navami": "2027-04-15", "akshaya_tritiya": "2027-05-09", "raksha_bandhan": "2027-08-17",
        "janmashtami": "2027-08-25", "ganesh_chaturthi": "2027-09-04", "dhanteras": "2027-10-27",
        "diwali": "2027-10-29", "govardhan_puja": "2027-10-30", "bhai_dooj": "2027-10-31",
        "chhath_puja": "2027-11-04", "karva_chauth": "2027-10-18", "sharad_purnima": "2027-10-14",
    }),
    "new-york": ((40.7128, -74.0060, "America/New_York"), {
        "makar_sankranti": "2027-01-14", "maha_shivaratri": "2027-03-06", "holika_dahan": "2027-03-21",
        "ram_navami": "2027-04-14", "akshaya_tritiya": "2027-05-08", "raksha_bandhan": "2027-08-16",
        "janmashtami": "2027-08-25", "ganesh_chaturthi": "2027-09-03", "dhanteras": "2027-10-26",
        "diwali": "2027-10-28", "govardhan_puja": "2027-10-29", "bhai_dooj": "2027-10-30",
        "chhath_puja": "2027-11-04", "dussehra": "2027-10-09", "karva_chauth": "2027-10-18",
    }),
    "bay-area": ((37.5485, -121.9886, "America/Los_Angeles"), {
        "maha_shivaratri": "2027-03-05", "diwali": "2027-10-28", "chhath_puja": "2027-11-03",
        "raksha_bandhan": "2027-08-16", "ganesh_chaturthi": "2027-09-03",
    }),
}


def test_matches_drik_2027():
    for place, (args, expected) in DRIK_2027.items():
        got = {f["key"]: f["date"] for f in festival_calendar(2027, *args)["festivals"]}
        for key, day in expected.items():
            assert got[key] == day, (place, key, got[key], day)


def test_output_shape_local_times():
    cal = festival_calendar(2027, 40.7128, -74.0060, "America/New_York")
    assert cal["timezone"] == "America/New_York"
    diwali = next(f for f in cal["festivals"] if f["key"] == "diwali")
    # Amavasya 28-10 20:48 IST -> 11:18 New York (EDT)
    assert diwali["tithi_start"] == "2027-10-28 11:18"
    assert [f["date"] for f in cal["festivals"]] == sorted(f["date"] for f in cal["festivals"])
