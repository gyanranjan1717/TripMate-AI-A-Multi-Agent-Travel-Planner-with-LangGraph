import unittest
from datetime import datetime
from unittest.mock import patch


class TestTripMateEnhancements(unittest.TestCase):
    def test_build_ics_calendar(self):
        from app import build_ics_calendar

        ics = build_ics_calendar(
            title="Tokyo Trip",
            itinerary="Day 1: Shibuya\nDay 2: Asakusa",
            start_date="2026-05-01",
        )
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("DTSTART;VALUE=DATE:20260501", ics)
        self.assertIn("DTEND;VALUE=DATE:20260502", ics)
        self.assertIn("SUMMARY:Tokyo Trip", ics)
        self.assertIn("Day 1: Shibuya\\nDay 2: Asakusa", ics)

    def test_flight_cache_and_fallback(self):
        import tools.flight_tool as ft

        ft._FLIGHT_CACHE.clear()
        with patch.object(ft, "API_KEY", None), patch.object(
            ft, "tavily_search", return_value="Mocked web flights"
        ) as mock_tavily:
            res = ft.search_flights("Plan a trip from Dhaka to Tokyo")
            self.assertIn("Mocked web flights", res)
            mock_tavily.assert_called_once()


if __name__ == "__main__":
    unittest.main()
