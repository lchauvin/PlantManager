"""MQTT sensor simulator — test the backend without physical sensors.

Usage:
    python backend/simulator.py                          # Continuous, all default plants
    python backend/simulator.py --once                   # Single round, then exit
    python backend/simulator.py --scenario dry-out       # Soil dries out over time
    python backend/simulator.py --scenario overwater     # Soil waterlogged
    python backend/simulator.py --scenario heat-wave     # Temperature spikes
    python backend/simulator.py --scenario low-battery   # Battery draining
    python backend/simulator.py --scenario dark-room     # Very low light
    python backend/simulator.py --plant basil --location kitchen  # Single plant
    python backend/simulator.py --interval 10            # Publish every 10 seconds
"""

import argparse
import json
import logging
import random
import sys
import time

import paho.mqtt.client as mqtt

from .config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("simulator")

# ---------------------------------------------------------------------------
# Default simulated plant roster
# ---------------------------------------------------------------------------

_DEFAULT_PLANTS = [
    # (location, plant_name, base_readings)
    ("kitchen",      "basil",       {"moisture": 55.0, "temperature": 22.0, "humidity": 55.0, "light": 8000.0, "battery": 3.8}),
    ("living-room",  "pothos",      {"moisture": 28.0, "temperature": 21.0, "humidity": 50.0, "light":  500.0, "battery": 3.9}),
    ("bedroom",      "snake-plant", {"moisture": 22.0, "temperature": 20.0, "humidity": 45.0, "light":  200.0, "battery": 3.7}),
    ("office",       "monstera",    {"moisture": 38.0, "temperature": 23.0, "humidity": 35.0, "light": 1200.0, "battery": 3.6}),
]

# ---------------------------------------------------------------------------
# Scenario definitions — applied per step
# ---------------------------------------------------------------------------

def _apply_scenario(scenario: str, step: int, reading: dict) -> dict:
    r = dict(reading)
    if scenario == "healthy":
        pass  # small noise only, added later

    elif scenario == "dry-out":
        r["moisture"] = max(0.0, r["moisture"] - step * 3.0)
        if r["moisture"] < 20:
            r["moisture"] = max(0.0, r["moisture"] - step * 2.0)

    elif scenario == "overwater":
        r["moisture"] = min(100.0, 85.0 + random.uniform(-2, 2))

    elif scenario == "heat-wave":
        r["temperature"] = min(45.0, r["temperature"] + step * 1.5)

    elif scenario == "low-battery":
        r["battery"] = max(3.0, 3.9 - step * 0.05)

    elif scenario == "dark-room":
        r["light"] = max(0.0, 30.0 + random.uniform(-10, 10))

    return r


def _add_noise(reading: dict, noise_pct: float = 0.02) -> dict:
    """Add small random perturbation to all numeric values."""
    return {
        k: round(v * (1 + random.uniform(-noise_pct, noise_pct)), 2)
        for k, v in reading.items()
    }


def _make_topic(location: str, plant_name: str) -> str:
    return f"plants/{location}/{plant_name}/sensors"


def publish_reading(client: mqtt.Client, location: str, plant_name: str, reading: dict) -> None:
    topic = _make_topic(location, plant_name)
    payload = json.dumps(reading)
    client.publish(topic, payload)
    logger.info("Published → %s: %s", topic, payload)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Plant sensor MQTT simulator")
    parser.add_argument("--once",     action="store_true",  help="Publish one round and exit")
    parser.add_argument("--scenario", default="healthy",
                        choices=["healthy", "dry-out", "overwater", "heat-wave", "low-battery", "dark-room"],
                        help="Simulation scenario")
    parser.add_argument("--interval", type=int,   default=30,   help="Seconds between rounds (default: 30)")
    parser.add_argument("--plant",    default=None,             help="Plant name (overrides default roster)")
    parser.add_argument("--location", default="test",           help="Location (used with --plant)")
    parser.add_argument("--test-notification", action="store_true",
                        help="Send a test Slack notification and exit (skips MQTT entirely)")
    args = parser.parse_args()

    if args.test_notification:
        from .notifier import send_alert
        logger.info("Sending test notification to Slack...")
        ok = send_alert(
            title="Plant Monitor - Test Notification",
            message="If you see this, your Slack webhook is working correctly.",
            severity="info",
            settings=settings,
        )
        sys.exit(0 if ok else 1)

    # Build plant list
    if args.plant:
        base = {"moisture": 45.0, "temperature": 22.0, "humidity": 50.0, "light": 1000.0, "battery": 3.8}
        plants = [(args.location, args.plant, base)]
    else:
        plants = _DEFAULT_PLANTS

    # Connect MQTT
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id="plant-simulator",
    )
    try:
        client.connect(settings.mqtt_host, settings.mqtt_port)
    except Exception as exc:
        logger.error("Cannot connect to MQTT broker at %s:%d — %s", settings.mqtt_host, settings.mqtt_port, exc)
        sys.exit(1)

    client.loop_start()
    logger.info(
        "Simulator started | broker=%s:%d | scenario=%s | interval=%ds",
        settings.mqtt_host, settings.mqtt_port, args.scenario, args.interval,
    )

    step = 0
    try:
        while True:
            for location, plant_name, base_reading in plants:
                reading = _apply_scenario(args.scenario, step, dict(base_reading))
                reading = _add_noise(reading)
                publish_reading(client, location, plant_name, reading)

            step += 1
            if args.once:
                break
            time.sleep(args.interval)

    except KeyboardInterrupt:
        logger.info("Simulator stopped.")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
