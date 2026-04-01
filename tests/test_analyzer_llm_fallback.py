import unittest
from dataclasses import dataclass

from backend.analyzer import get_ai_diagnosis
from backend.plant_profiles import PlantProfile


class _FailingLlm:
    def chat(self, system_prompt: str, user_prompt: str) -> str:
        raise RuntimeError("llm unavailable")


@dataclass
class _DummyProfile:
    display_name: str = "Test Plant"
    moisture_min: float = 20
    moisture_max: float = 60
    temperature_min: float = 15
    temperature_max: float = 30
    humidity_min: float = 30
    humidity_max: float = 70
    light_min: float = 100
    light_max: float = 20000
    light_preference: str = "medium indirect"
    watering_notes: str = "Water when dry"


class AnalyzerLlmFallbackTests(unittest.TestCase):
    def test_llm_failure_sets_non_llm_diagnosis(self) -> None:
        diagnosis = get_ai_diagnosis(
            reading={"moisture": 10, "temperature": 22, "humidity": 50, "light": 900, "battery": 3.8},
            profile=PlantProfile(**_DummyProfile().__dict__),
            trend=[],
            flags=["moisture_low"],
            llm=_FailingLlm(),
            plant_name="basil",
        )
        self.assertFalse(diagnosis.is_llm_generated)
        self.assertIn("LLM unavailable", diagnosis.status_line)


if __name__ == "__main__":
    unittest.main()
