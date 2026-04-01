# AI-Powered Plant Monitoring System — Project Brief

## Project overview

Build a smart plant monitoring system using LILYGO T-HiGrow ESP32 sensors connected to an AI backend that analyzes plant health and sends phone notifications when a plant needs attention.

## Architecture

```
[T-HiGrow sensors] → WiFi/MQTT → [Mosquitto broker] → [Python backend + DB] → [Claude API] → [Ntfy/Pushover notifications]
```

### Layer 1: Sensors (LILYGO T-HiGrow ESP32)

Each T-HiGrow board includes:
- Capacitive soil moisture sensor (GPIO32, analog)
- DHT11 or BME280 temperature/humidity sensor (varies by board revision)
- BH1750 light sensor (I2C)
- Battery voltage monitoring
- WiFi + Bluetooth (ESP32)
- Battery connector (newer revisions: 500mAh LiPo; older: 18650)

**Firmware:** Flash with ESPHome (recommended). Each board publishes sensor readings via MQTT every 15–30 minutes, then enters deep sleep for battery life.

**Important hardware notes:**
- GPIO4 must be set HIGH on boot for sensors to work
- I2C ports need manual config for BH1750 light sensor
- Soil moisture sensor is capacitive (not resistive) — longer lifespan, needs calibration
- Board revisions exist: newer ones use standalone ESP32 chip + 500mAh LiPo instead of ESP32 module + 18650
- Soil moisture readings become inaccurate below 3.5V battery — monitor battery level
- DHT11 humidity readings drift at low voltage (below 3.3V)

**Calibration process:**
1. Flash ESPHome firmware via USB
2. Record dry readings (sensor in air, stable for 10 min)
3. Record wet readings (sensor submerged to white line)
4. Set `moisture_min`, `moisture_max`, `conductivity_min`, `conductivity_max` in YAML config
5. Re-flash with calibrated values

### Layer 2: Data hub

- **MQTT broker:** Mosquitto running on Raspberry Pi (local) or a small cloud VM
- **Topic structure:** `plants/{location}/{plant_name}/sensors` (e.g., `plants/kitchen/basil/sensors`)
- **Storage:** InfluxDB for time-series data (or SQLite for simplicity)
- **Data stored per reading:** soil_moisture_pct, temperature_c, humidity_pct, light_lux, battery_voltage, timestamp

### Layer 3: AI brain (Python backend)

The backend is a Python service that:
1. Subscribes to MQTT topics for all sensors
2. Stores readings in the database
3. Maintains a plant profiles database (species, ideal moisture range, light needs, temp preferences, watering frequency)
4. On each new reading, compares actual vs ideal thresholds
5. If any value is flagged, sends context to Claude API for natural-language diagnosis
6. Claude API receives: current readings, plant profile, recent trend (last 24h), and any anomalies
7. Returns a human-readable assessment + recommended action

**Example Claude API prompt:**
```
You are a plant care expert. Analyze this sensor data for a {plant_species}:

Current readings:
- Soil moisture: {moisture}%
- Temperature: {temp}°C
- Humidity: {humidity}%
- Light: {light} lux

Plant profile:
- Preferred moisture: {min}–{max}%
- Light needs: {light_preference}
- Temperature range: {temp_min}–{temp_max}°C

Trend (last 24h): moisture dropped from {prev}% to {current}%.

Provide: (1) a one-line status, (2) whether action is needed and urgency level,
(3) specific recommended action if any.
```

### Layer 4: Notifications

- **Urgent alerts:** Sent immediately via Ntfy (free, open source) or Pushover ($5 one-time) when AI flags a plant needing attention
- **Daily digest:** Morning summary (8 AM) of all plants — status, any trends, upcoming care needs
- **Optional web dashboard:** Simple Flask/FastAPI page showing live readings and history charts

## Tech stack summary

| Component | Technology | Notes |
|-----------|-----------|-------|
| Sensor firmware | ESPHome | YAML config, OTA updates, MQTT built-in |
| MQTT broker | Mosquitto | Raspberry Pi or cloud VM |
| Database | InfluxDB or SQLite | Time-series storage |
| Backend | Python (paho-mqtt + schedule) | Subscriber, analyzer, notifier |
| AI analysis | Claude API (claude-sonnet-4-20250514) | Plant diagnosis prompts |
| Notifications | Ntfy or Pushover | Push to phone |
| Dashboard (optional) | Flask + Chart.js | Live view of readings |

## Implementation roadmap

### Phase 1: Sensor setup
- [ ] Flash ESPHome on each T-HiGrow
- [ ] Configure WiFi + MQTT in YAML
- [ ] Calibrate each sensor (dry/wet readings)
- [ ] Verify MQTT messages arriving at broker

### Phase 2: Data pipeline
- [ ] Install Mosquitto on Raspberry Pi or server
- [ ] Set up InfluxDB or SQLite
- [ ] Write Python MQTT subscriber that stores readings
- [ ] Test data flowing end-to-end

### Phase 3: Plant profiles + AI
- [ ] Create plant profiles DB (JSON or SQLite table)
- [ ] Implement threshold checking logic
- [ ] Integrate Claude API for diagnosis
- [ ] Test with simulated out-of-range readings

### Phase 4: Notifications
- [ ] Set up Ntfy server or Pushover account
- [ ] Implement alert sending on AI flags
- [ ] Implement daily digest cron job
- [ ] Test notification delivery on phone

### Phase 5: Polish
- [ ] Add web dashboard (optional)
- [ ] Tune thresholds and AI prompts based on real data
- [ ] Add OTA firmware update capability
- [ ] Handle sensor offline detection

## Key files to create

```
plant-monitor/
├── esphome/
│   ├── higrow-sensor-1.yaml      # ESPHome config per sensor
│   └── higrow-sensor-2.yaml
├── backend/
│   ├── main.py                   # MQTT subscriber + orchestrator
│   ├── analyzer.py               # Threshold checks + Claude API calls
│   ├── notifier.py               # Ntfy/Pushover integration
│   ├── plant_profiles.py         # Plant species data
│   ├── database.py               # DB read/write layer
│   └── config.py                 # API keys, MQTT settings
├── dashboard/                    # Optional web UI
│   ├── app.py
│   └── templates/
├── CLAUDE.md                     # Claude Code project context
├── requirements.txt
└── README.md
```

## Resources

- ESPHome T-HiGrow config: https://bruvv.github.io/LILYGO-T-Higrow-Esphome/
- ESPHome GitHub repo: https://github.com/bruvv/LILYGO-T-Higrow-Esphome
- LILYGO product page: https://lilygo.cc/en-us/products/t-higrow
- Ntfy (notifications): https://ntfy.sh
- Pushover: https://pushover.net
