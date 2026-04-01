import unittest

from backend.main import _validate_payload


class ValidatePayloadTests(unittest.TestCase):
    def test_validate_payload_accepts_valid_numbers(self) -> None:
        payload = {
            "moisture": 45,
            "temperature": "22.5",
            "humidity": 60,
            "light": 1200,
            "battery": 3.8,
        }
        validated = _validate_payload("plants/kitchen/basil/sensors", payload)
        self.assertIsNotNone(validated)
        assert validated is not None
        self.assertEqual(validated["temperature"], 22.5)

    def test_validate_payload_rejects_null_values(self) -> None:
        payload = {
            "moisture": None,
            "temperature": 22.5,
            "humidity": 60,
            "light": 1200,
            "battery": 3.8,
        }
        validated = _validate_payload("plants/kitchen/basil/sensors", payload)
        self.assertIsNone(validated)

    def test_validate_payload_rejects_out_of_range(self) -> None:
        payload = {
            "moisture": 45,
            "temperature": 22.5,
            "humidity": 60,
            "light": 1200,
            "battery": 9.9,
        }
        validated = _validate_payload("plants/kitchen/basil/sensors", payload)
        self.assertIsNone(validated)


if __name__ == "__main__":
    unittest.main()
