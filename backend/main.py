"""Plant monitor backend — entry point.

Subscribes to MQTT, processes sensor readings, and schedules the daily digest.

Usage:
    python backend/main.py
"""

import json
import logging
import math
import signal
import sys
import time

import paho.mqtt.client as mqtt
import schedule

from .config import settings
from .database import Database
from .llm_client import create_llm_client
from .plant_profiles import PlantProfileManager
from .analyzer import analyze_reading, generate_daily_digest
from .notifier import notify_on_analysis, send_daily_digest

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%SZ",
)
logging.Formatter.converter = time.gmtime   # UTC timestamps in logs
logger = logging.getLogger("plant_monitor")

# ---------------------------------------------------------------------------
# MQTT callbacks
# ---------------------------------------------------------------------------

MQTT_TOPIC = "plants/#"
_REQUIRED_FIELDS = {"moisture", "temperature", "humidity", "light", "battery"}
_FIELD_RANGES: dict[str, tuple[float, float]] = {
    "moisture": (0.0, 100.0),
    "temperature": (-40.0, 85.0),
    "humidity": (0.0, 100.0),
    "light": (0.0, 200000.0),
    "battery": (0.0, 6.0),
}


def _validate_payload(topic: str, payload: dict) -> dict[str, float] | None:
    missing = _REQUIRED_FIELDS - payload.keys()
    if missing:
        logger.warning("Payload on %s missing fields: %s", topic, sorted(missing))
        return None

    validated: dict[str, float] = {}
    for field in sorted(_REQUIRED_FIELDS):
        raw_value = payload.get(field)
        if raw_value is None:
            logger.warning("Payload on %s has null field: %s", topic, field)
            return None
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            logger.warning("Payload on %s has non-numeric %s=%r", topic, field, raw_value)
            return None
        if not math.isfinite(value):
            logger.warning("Payload on %s has non-finite %s=%r", topic, field, raw_value)
            return None

        low, high = _FIELD_RANGES[field]
        if value < low or value > high:
            logger.warning(
                "Payload on %s has out-of-range %s=%s (expected %.2f..%.2f)",
                topic,
                field,
                value,
                low,
                high,
            )
            return None
        validated[field] = value
    return validated


def _make_on_message(db: Database, profile_manager: PlantProfileManager, llm):
    def on_message(client, userdata, msg):
        topic = msg.topic
        try:
            try:
                payload = json.loads(msg.payload.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                logger.warning("Invalid payload on %s: %s", topic, exc)
                return

            if not isinstance(payload, dict):
                logger.warning("Payload on %s must be a JSON object", topic)
                return

            # Parse topic: plants/{location}/{plant_name}/sensors
            parts = topic.split("/")
            if len(parts) != 4 or parts[0] != "plants" or parts[3] != "sensors":
                logger.debug("Ignoring unexpected topic: %s", topic)
                return

            location, plant_name = parts[1], parts[2]
            reading = _validate_payload(topic, payload)
            if reading is None:
                return

            logger.info("Reading - %s/%s: %s", location, plant_name, reading)

            # Track device IP if included in payload
            ip_address = payload.get("ip") if isinstance(payload.get("ip"), str) else None
            db.update_device_info(location, plant_name, ip_address)

            # Store in DB
            db.store_reading(
                location=location,
                plant_name=plant_name,
                moisture=reading["moisture"],
                temperature=reading["temperature"],
                humidity=reading["humidity"],
                light=reading["light"],
                battery=reading["battery"],
            )

            # Fetch trend and profile (dashboard assignment takes precedence)
            trend = db.get_recent_readings(location, plant_name, hours=24)
            assigned_key = db.get_profile_assignment(location, plant_name)
            if assigned_key and assigned_key in profile_manager.all_profiles():
                profile = profile_manager.all_profiles()[assigned_key]
            else:
                profile = profile_manager.get_profile(plant_name)

            # Analyze
            threshold, diagnosis = analyze_reading(
                reading=reading,
                location=location,
                plant_name=plant_name,
                profile=profile,
                trend=trend,
                db=db,
                llm=llm,
                settings=settings,
            )

            # Notify + log alert
            if diagnosis is not None:
                diagnosis_text = (
                    diagnosis.status_line
                    + (f" - {diagnosis.recommendation}" if diagnosis.recommendation else "")
                )
                sent = notify_on_analysis(
                    location=location,
                    plant_name=plant_name,
                    severity=threshold.severity,
                    flags=threshold.flags,
                    diagnosis_text=diagnosis_text,
                    settings=settings,
                )
                if sent:
                    db.store_alert(
                        location=location,
                        plant_name=plant_name,
                        alert_type="ai_diagnosis" if diagnosis.is_llm_generated else "threshold_alert",
                        severity=threshold.severity,
                        message=diagnosis_text,
                        ai_response=diagnosis.full_response,
                    )
            elif threshold.severity != "ok":
                # Flagged but on cooldown - log without sending
                detail_str = "; ".join(threshold.details.values())
                logger.info("Suppressed alert (cooldown) for %s/%s: %s", location, plant_name, detail_str)
        except Exception:
            logger.exception("Unhandled error while processing message on %s", topic)

    return on_message


def _make_on_connect(client):
    def on_connect(cl, userdata, connect_flags, reason_code, properties):
        if reason_code == 0:
            logger.info("Connected to MQTT broker, subscribing to %s", MQTT_TOPIC)
            cl.subscribe(MQTT_TOPIC)
        else:
            logger.error("MQTT connection failed, reason code: %s", reason_code)
    return on_connect


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

def _make_digest_job(db: Database, profile_manager: PlantProfileManager, llm):
    def run_daily_digest():
        logger.info("Running daily digest")
        digest = generate_daily_digest(db, profile_manager, llm)
        logger.info("Daily digest:\n%s", digest)
        send_daily_digest(digest, settings)
    return run_daily_digest


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

_running = True


def _install_signal_handlers() -> None:
    def _handle_signal(signum, _frame):
        global _running
        logger.info("Received signal %s, stopping...", signum)
        _running = False

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            signal.signal(sig, _handle_signal)
        except ValueError:
            logger.debug("Skipping signal handler setup for %s", sig)


def _shutdown(client: mqtt.Client, db: Database):
    global _running
    logger.info("Shutting down...")
    _running = False
    client.loop_stop()
    client.disconnect()
    db.close()


def main():
    global _running

    logger.info("Starting plant monitor backend")
    _install_signal_handlers()

    try:
        db = Database(settings.db_path)
        profile_manager = PlantProfileManager(settings.plant_profiles_path)
    except Exception as exc:
        logger.error("Startup validation failed: %s", exc)
        sys.exit(1)

    try:
        llm = create_llm_client(settings)
    except ValueError as exc:
        logger.error("LLM client setup failed: %s", exc)
        sys.exit(1)

    # MQTT client (paho-mqtt 2.x)
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="plant-monitor-backend",
    )
    client.on_connect = _make_on_connect(client)
    client.on_message = _make_on_message(db, profile_manager, llm)

    try:
        client.connect(settings.mqtt_host, settings.mqtt_port)
    except Exception as exc:
        logger.error("Cannot connect to MQTT broker at %s:%d — %s", settings.mqtt_host, settings.mqtt_port, exc)
        sys.exit(1)

    client.loop_start()

    # Daily digest scheduler
    digest_hour = f"{settings.daily_digest_hour:02d}:00"
    schedule.every().day.at(digest_hour).do(_make_digest_job(db, profile_manager, llm))
    logger.info("Daily digest scheduled at %s UTC", digest_hour)

    logger.info("Plant monitor running. Press Ctrl+C to stop.")
    try:
        while _running:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        _shutdown(client, db)
        logger.info("Goodbye.")


if __name__ == "__main__":
    main()
