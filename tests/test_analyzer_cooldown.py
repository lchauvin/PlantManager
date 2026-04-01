import unittest
from datetime import datetime, timedelta, timezone

from backend.analyzer import _is_on_cooldown


class _FakeDb:
    def __init__(self, timestamp: str | None) -> None:
        self._timestamp = timestamp

    def get_last_alert_time(self, location: str, plant_name: str) -> str | None:
        return self._timestamp


class CooldownTests(unittest.TestCase):
    def test_returns_false_when_no_alert_exists(self) -> None:
        self.assertFalse(_is_on_cooldown(_FakeDb(None), "kitchen", "basil", 60))

    def test_accepts_z_suffix_timestamp(self) -> None:
        ts = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat().replace("+00:00", "Z")
        self.assertTrue(_is_on_cooldown(_FakeDb(ts), "kitchen", "basil", 60))

    def test_handles_naive_timestamp_as_utc(self) -> None:
        ts = (datetime.now(timezone.utc) - timedelta(minutes=10)).replace(tzinfo=None).isoformat()
        self.assertTrue(_is_on_cooldown(_FakeDb(ts), "kitchen", "basil", 60))

    def test_invalid_timestamp_fails_open(self) -> None:
        self.assertFalse(_is_on_cooldown(_FakeDb("not-a-timestamp"), "kitchen", "basil", 60))


if __name__ == "__main__":
    unittest.main()
