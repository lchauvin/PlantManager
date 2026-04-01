import json
import tempfile
import unittest
from pathlib import Path

from backend.plant_profiles import PlantProfileManager


class PlantProfileValidationTests(unittest.TestCase):
    def test_requires_default_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "profiles.json"
            path.write_text(json.dumps({"basil": {}}), encoding="utf-8")
            with self.assertRaises(ValueError):
                PlantProfileManager(path)

    def test_rejects_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "profiles.json"
            path.write_text("{invalid", encoding="utf-8")
            with self.assertRaises(ValueError):
                PlantProfileManager(path)


if __name__ == "__main__":
    unittest.main()
