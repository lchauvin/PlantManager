# CLAUDE.md — Plant Monitoring System

## Project context

This is an AI-powered plant monitoring system. LILYGO T-HiGrow ESP32 sensors collect soil moisture, temperature, humidity, and light data from houseplants. Data flows via MQTT to a Python backend that applies threshold checks, optionally calls an LLM for diagnosis, and sends Slack notifications when plants need attention.

## Architecture

Sensors (ESPHome/MQTT) -> Mosquitto broker -> Python backend -> LLM provider (Anthropic/OpenAI/Ollama) for diagnosis -> Slack webhook alerts

## Tech stack

- **Sensors:** LILYGO T-HiGrow ESP32, flashed with ESPHome, publishing via MQTT
- **Broker:** Mosquitto MQTT
- **Backend:** Python 3.12+
- **Libraries:** paho-mqtt, anthropic, openai, requests, schedule, sqlite3, python-dotenv
- **AI:** Provider selected by `LLM_PROVIDER` (`anthropic`, `openai`, `ollama`)
- **Notifications:** Slack Incoming Webhook
- **Dashboard (optional):** Flask + Chart.js

## Project structure

```
plant-monitor/
├── esphome/              # ESPHome YAML configs for each sensor
├── backend/
│   ├── main.py           # Entry point — MQTT subscriber + scheduler
│   ├── analyzer.py       # Threshold logic + Claude API plant diagnosis
│   ├── notifier.py       # Push notification delivery (Slack Incoming Webhook)
│   ├── plant_profiles.py # Plant species care profiles (ideal ranges)
│   ├── database.py       # Time-series read/write (SQLite)
│   ├── config.py         # Settings: API keys, MQTT host, DB path
│   ├── dashboard.py      # Flask web dashboard (charts, status, profile config)
│   └── templates/
│       └── dashboard.html
├── requirements.txt
└── CLAUDE.md
```

## Conventions

- Python code follows PEP 8
- Use type hints throughout
- Config via environment variables or a `.env` file (python-dotenv), never hardcoded secrets
- MQTT topics follow: `plants/{location}/{plant_name}/sensors`
- Sensor data payloads are JSON: `{"moisture": 45, "temperature": 23.5, "humidity": 60, "light": 1200, "battery": 3.8}`
- All timestamps in UTC (ISO 8601)
- Logging with the standard `logging` module, not print statements

## Key design decisions

- **Threshold-first, AI-second:** Simple range checks run first (fast, free). LLM calls are only made when something is flagged or for the daily digest — this keeps costs low.
- **Plant profiles are local:** Species care data lives in a JSON file or SQLite table, not fetched from an API.
- **Deep sleep on sensors:** T-HiGrow boards sleep between readings (15–30 min intervals) to extend battery life.
- **OTA updates:** After initial USB flash, ESPHome supports over-the-air firmware updates via WiFi.

## Hardware notes (T-HiGrow)

- GPIO4 must be HIGH on boot for sensors to power on
- Soil moisture is analog — needs per-sensor calibration (dry/wet values in ESPHome YAML)
- Readings become inaccurate below 3.5V battery
- Board revisions exist: check if yours has DHT11 or BME280, and 18650 or LiPo battery
- BH1750 light sensor uses I2C — may need manual pin config

## Commands

```bash
# Install Python dependencies
pip install -r requirements.txt

# Run the backend
python -m backend.main

# Alternate entrypoint
python main.py

# Flash ESPHome to a sensor (first time, via USB)
esphome run esphome/higrow-sensor-1.yaml

# Flash ESPHome OTA (subsequent updates)
esphome run esphome/higrow-sensor-1.yaml --device <sensor-ip>

# Run the web dashboard (default: http://0.0.0.0:5000)
python -m backend.dashboard
```

## Environment variables

```
MQTT_HOST=localhost
MQTT_PORT=1883
LLM_PROVIDER=anthropic
LLM_MODEL=
LLM_API_KEY=your-llm-api-key-here
OLLAMA_HOST=http://localhost:11434
DB_PATH=data/plant_monitor.db
PLANT_PROFILES_PATH=data/plant_profiles.json
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/your/workspace/webhook
LOG_LEVEL=INFO
DAILY_DIGEST_HOUR=8
ALERT_COOLDOWN_MINUTES=60
DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=5000
```

## Current status

Project is in active implementation. See `plant-monitor-project-brief.md` for architecture background and hardware notes.
