"""Plant health analysis — threshold checks and LLM diagnosis."""

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta

from .config import Settings
from .database import Database
from .llm_client import LLMClient
from .plant_profiles import PlantProfile, PlantProfileManager

logger = logging.getLogger(__name__)

# How far outside a range (as a fraction of the range width) triggers "urgent"
_URGENT_OVERSHOOT = 0.25
# Battery voltage thresholds (from hardware notes)
_BATTERY_LOW = 2.0
_BATTERY_CRITICAL = 1.0

_SYSTEM_PROMPT = (
    "You are a plant care expert. Be concise and practical. "
    "Respond strictly in the format requested — no extra text."
)

_DIAGNOSIS_TEMPLATE = """\
Analyze this sensor data for a {species} ({display_name}):

Current readings:
- Soil moisture: {moisture}%
- Temperature:   {temperature}°C
- Humidity:      {humidity}%
- Light:         {light} lux
- Battery:       {battery}V

Plant profile:
- Preferred moisture:     {moisture_min}–{moisture_max}%
- Preferred temperature:  {temp_min}–{temp_max}°C
- Preferred humidity:     {humidity_min}–{humidity_max}%
- Light needs:            {light_preference}

Flags triggered: {flags}

24-hour trend: {trend_summary}

Respond in this exact format (one value per line, no extra text):
STATUS: <one-line status>
ACTION_NEEDED: <yes or no>
URGENCY: <none, low, medium, or high>
RECOMMENDATION: <specific action, 1–2 sentences>
"""

_DIGEST_TEMPLATE = """\
Provide a brief morning summary for the following houseplants.
For each plant, give a 1-line status and any care action needed today.

{plant_summaries}

Respond with a short, readable summary a plant owner would find useful.
"""


@dataclass
class ThresholdResult:
    location: str
    plant_name: str
    flags: list[str] = field(default_factory=list)
    severity: str = "ok"          # ok | warning | urgent
    details: dict[str, str] = field(default_factory=dict)


@dataclass
class DiagnosisResult:
    status_line: str = ""
    action_needed: bool = False
    urgency: str = "none"         # none | low | medium | high
    recommendation: str = ""
    full_response: str = ""
    is_llm_generated: bool = True


def check_thresholds(reading: dict, profile: PlantProfile, location: str, plant_name: str) -> ThresholdResult:
    """Run fast range checks against the plant profile. No LLM calls."""
    result = ThresholdResult(location=location, plant_name=plant_name)

    def _check(metric: str, value: float | None, low: float, high: float, unit: str = "") -> None:
        if value is None:
            return
        span = high - low
        if value < low:
            overshoot = (low - value) / span if span else 1.0
            result.flags.append(f"{metric}_low")
            result.details[f"{metric}_low"] = (
                f"{metric.replace('_', ' ').title()} {value}{unit} is below minimum {low}{unit}"
            )
            if overshoot >= _URGENT_OVERSHOOT:
                result.severity = "urgent"
            elif result.severity == "ok":
                result.severity = "warning"
        elif value > high:
            overshoot = (value - high) / span if span else 1.0
            result.flags.append(f"{metric}_high")
            result.details[f"{metric}_high"] = (
                f"{metric.replace('_', ' ').title()} {value}{unit} is above maximum {high}{unit}"
            )
            if overshoot >= _URGENT_OVERSHOOT:
                result.severity = "urgent"
            elif result.severity == "ok":
                result.severity = "warning"

    _check("moisture",    reading.get("moisture"),    profile.moisture_min,    profile.moisture_max,    "%")
    _check("temperature", reading.get("temperature"), profile.temperature_min, profile.temperature_max, "°C")
    _check("humidity",    reading.get("humidity"),    profile.humidity_min,    profile.humidity_max,    "%")
    _check("light",       reading.get("light"),       profile.light_min,       profile.light_max,       " lux")

    # Battery check (hardware-specific thresholds)
    battery = reading.get("battery")
    if battery is not None:
        if battery < _BATTERY_CRITICAL:
            result.flags.append("battery_low")
            result.details["battery_low"] = f"Battery critical: {battery}V (replace soon)"
            result.severity = "urgent"
        elif battery < _BATTERY_LOW:
            result.flags.append("battery_low")
            result.details["battery_low"] = f"Battery low: {battery}V"
            if result.severity == "ok":
                result.severity = "warning"

    return result


def _build_trend_summary(trend: list[dict]) -> str:
    if len(trend) < 2:
        return "insufficient data"
    first = trend[0]
    last = trend[-1]
    parts = []
    for key in ("moisture", "temperature", "humidity", "light"):
        v0 = first.get(key)
        v1 = last.get(key)
        if v0 is not None and v1 is not None:
            delta = v1 - v0
            direction = "up" if delta > 0 else ("down" if delta < 0 else "stable")
            parts.append(f"{key} {direction} {abs(delta):.1f}")
    return "; ".join(parts) if parts else "no significant change"


def get_ai_diagnosis(
    reading: dict,
    profile: PlantProfile,
    trend: list[dict],
    flags: list[str],
    llm: LLMClient,
    plant_name: str,
) -> DiagnosisResult:
    """Call the LLM for a natural-language diagnosis. Provider-agnostic."""
    prompt = _DIAGNOSIS_TEMPLATE.format(
        species=plant_name,
        display_name=profile.display_name,
        moisture=reading.get("moisture", "N/A"),
        temperature=reading.get("temperature", "N/A"),
        humidity=reading.get("humidity", "N/A"),
        light=reading.get("light", "N/A"),
        battery=reading.get("battery", "N/A"),
        moisture_min=profile.moisture_min,
        moisture_max=profile.moisture_max,
        temp_min=profile.temperature_min,
        temp_max=profile.temperature_max,
        humidity_min=profile.humidity_min,
        humidity_max=profile.humidity_max,
        light_preference=profile.light_preference,
        flags=", ".join(flags) if flags else "none",
        trend_summary=_build_trend_summary(trend),
    )

    try:
        raw = llm.chat(_SYSTEM_PROMPT, prompt)
        return _parse_diagnosis(raw)
    except Exception as exc:
        logger.error("LLM diagnosis failed: %s", exc)
        return DiagnosisResult(
            status_line="Threshold alert (LLM unavailable)",
            recommendation="Triggered flags: " + (", ".join(flags) if flags else "unknown"),
            is_llm_generated=False,
        )


def _parse_diagnosis(raw: str) -> DiagnosisResult:
    lines = {
        k.strip(): v.strip()
        for line in raw.strip().splitlines()
        if ":" in line
        for k, v in [line.split(":", 1)]
    }
    return DiagnosisResult(
        status_line=lines.get("STATUS", ""),
        action_needed=lines.get("ACTION_NEEDED", "no").lower() == "yes",
        urgency=lines.get("URGENCY", "none").lower(),
        recommendation=lines.get("RECOMMENDATION", ""),
        full_response=raw,
    )


def _is_on_cooldown(db: Database, location: str, plant_name: str, cooldown_minutes: int) -> bool:
    last_ts = db.get_last_alert_time(location, plant_name)
    if not last_ts:
        return False
    timestamp = last_ts.strip()
    if timestamp.endswith("Z"):
        timestamp = f"{timestamp[:-1]}+00:00"
    try:
        last_dt = datetime.fromisoformat(timestamp)
    except ValueError:
        logger.warning(
            "Invalid alert timestamp for cooldown check on %s/%s: %r",
            location,
            plant_name,
            last_ts,
        )
        return False

    if last_dt.tzinfo is None:
        last_dt = last_dt.replace(tzinfo=timezone.utc)
    else:
        last_dt = last_dt.astimezone(timezone.utc)

    return datetime.now(timezone.utc) - last_dt < timedelta(minutes=cooldown_minutes)


def analyze_reading(
    reading: dict,
    location: str,
    plant_name: str,
    profile: PlantProfile,
    trend: list[dict],
    db: Database,
    llm: LLMClient,
    settings: Settings,
) -> tuple[ThresholdResult, DiagnosisResult | None]:
    """Threshold check first; LLM only when flagged and not on cooldown."""
    threshold = check_thresholds(reading, profile, location, plant_name)

    if threshold.severity == "ok":
        logger.debug("%s/%s — all thresholds OK", location, plant_name)
        return threshold, None

    if _is_on_cooldown(db, location, plant_name, settings.alert_cooldown_minutes):
        logger.info(
            "%s/%s — thresholds flagged but LLM on cooldown (%dm)",
            location, plant_name, settings.alert_cooldown_minutes,
        )
        return threshold, None

    logger.info("%s/%s — %s flags: %s", location, plant_name, threshold.severity, threshold.flags)
    diagnosis = get_ai_diagnosis(reading, profile, trend, threshold.flags, llm, plant_name)
    return threshold, diagnosis


def generate_daily_digest(
    db: Database,
    profile_manager: PlantProfileManager,
    llm: LLMClient,
) -> str:
    """Generate a morning digest for all known plants. Always calls the LLM."""
    plants = db.get_all_plants()
    if not plants:
        return "No plant data recorded yet."

    summaries = []
    for location, plant_name in plants:
        latest = db.get_latest_reading(location, plant_name)
        if not latest:
            continue
        profile = profile_manager.get_profile(plant_name)
        trend = db.get_recent_readings(location, plant_name, hours=24)
        threshold = check_thresholds(latest, profile, location, plant_name)
        trend_summary = _build_trend_summary(trend)
        summaries.append(
            f"- {location}/{plant_name} ({profile.display_name}): "
            f"moisture={latest.get('moisture')}%, temp={latest.get('temperature')}°C, "
            f"humidity={latest.get('humidity')}%, light={latest.get('light')} lux, "
            f"battery={latest.get('battery')}V | "
            f"status={threshold.severity} flags={threshold.flags or 'none'} | "
            f"trend: {trend_summary}"
        )

    if not summaries:
        return "No recent readings available."

    prompt = _DIGEST_TEMPLATE.format(plant_summaries="\n".join(summaries))
    try:
        return llm.chat(_SYSTEM_PROMPT, prompt)
    except Exception as exc:
        logger.error("Daily digest LLM call failed: %s", exc)
        return "Daily digest unavailable (LLM error).\n\n" + "\n".join(summaries)
