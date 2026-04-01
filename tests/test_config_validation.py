import os
import unittest
from unittest.mock import patch

from backend.config import load_settings


class ConfigValidationTests(unittest.TestCase):
    def test_rejects_invalid_mqtt_port(self) -> None:
        with patch.dict(os.environ, {"MQTT_PORT": "bad"}, clear=False):
            with self.assertRaises(ValueError):
                load_settings()

    def test_rejects_invalid_digest_hour(self) -> None:
        with patch.dict(os.environ, {"DAILY_DIGEST_HOUR": "24"}, clear=False):
            with self.assertRaises(ValueError):
                load_settings()

    def test_rejects_invalid_log_level(self) -> None:
        with patch.dict(os.environ, {"LOG_LEVEL": "TRACE"}, clear=False):
            with self.assertRaises(ValueError):
                load_settings()

    def test_resolves_relative_paths_to_project_root(self) -> None:
        with patch.dict(
            os.environ,
            {
                "DB_PATH": "data/test.db",
                "PLANT_PROFILES_PATH": "data/plant_profiles.json",
            },
            clear=False,
        ):
            settings = load_settings()
        self.assertTrue(str(settings.db_path).endswith("data\\test.db"))
        self.assertTrue(str(settings.plant_profiles_path).endswith("data\\plant_profiles.json"))


if __name__ == "__main__":
    unittest.main()
