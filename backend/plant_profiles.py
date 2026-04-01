"""Plant species care profiles — loaded from a local JSON file."""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class PlantProfile:
    display_name: str
    moisture_min: float
    moisture_max: float
    temperature_min: float
    temperature_max: float
    humidity_min: float
    humidity_max: float
    light_min: float
    light_max: float
    light_preference: str
    watering_notes: str


class PlantProfileManager:
    def __init__(self, profiles_path: Path) -> None:
        try:
            with profiles_path.open("r", encoding="utf-8") as f:
                raw = json.load(f)
        except FileNotFoundError as exc:
            raise ValueError(f"Plant profiles file not found: {profiles_path}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in plant profiles file: {profiles_path}") from exc

        if not isinstance(raw, dict):
            raise ValueError(f"Plant profiles must be a JSON object: {profiles_path}")
        if "default" not in raw:
            raise ValueError("Plant profiles must include a 'default' profile")

        profiles: dict[str, PlantProfile] = {}
        for key, data in raw.items():
            if not isinstance(data, dict):
                raise ValueError(f"Profile {key!r} must be an object")
            try:
                profiles[key] = PlantProfile(**data)
            except TypeError as exc:
                raise ValueError(f"Invalid profile data for {key!r}: {exc}") from exc

        self._profiles = profiles
        logger.info("Loaded %d plant profiles from %s", len(self._profiles), profiles_path)

    def get_profile(self, plant_name: str) -> PlantProfile:
        """Return profile for plant_name, falling back to 'default'."""
        key = plant_name.lower().replace("-", "_").replace(" ", "_")
        if key in self._profiles:
            return self._profiles[key]
        logger.debug("No profile found for %r — using default", plant_name)
        return self._profiles["default"]

    def list_profiles(self) -> list[str]:
        return [k for k in self._profiles if k != "default"]

    def all_profiles(self) -> dict[str, PlantProfile]:
        """Return all profiles, including default."""
        return dict(self._profiles)
