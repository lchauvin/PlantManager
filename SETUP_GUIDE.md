# Plant Manager Rebuild Guide (Windows)

This guide rebuilds the full project from scratch:

- Python environment
- Mosquitto broker
- ESPHome sensor firmware
- Backend and dashboard
- Optional auto-start on reboot

Use this as the canonical "from zero to running" runbook.

## 1) Prerequisites

- Windows 10/11
- Python 3.12+
- Git
- USB data cable for LILYGO T-HiGrow
- LILYGO T-HiGrow board (this guide assumes DHT11 Kit CH9102 `Q129`)

## 2) Clone Project and Create Environment

```powershell
git clone <your-repo-url> D:\Python\PlantManager
cd D:\Python\PlantManager
python -m venv .venv
.\.venv\Scripts\activate
python -m pip install -r requirements.txt
```

If you use `uv`, you can also run:

```powershell
uv sync
```

## 3) Configure Environment Variables

Copy and edit `.env`:

```powershell
copy .env.example .env
```

Set at minimum:

```env
MQTT_HOST=192.168.2.21
MQTT_PORT=1883
LLM_PROVIDER=ollama
LLM_MODEL=llama3.1
SLACK_WEBHOOK_URL=<your-webhook-url>
ALERT_COOLDOWN_MINUTES=1
```

Notes:

- If broker runs on the same machine and listens on LAN + localhost, `MQTT_HOST` can be `localhost` or LAN IP.
- Keep backend and sensor pointed to the same broker endpoint to avoid confusion.

## 4) Install Mosquitto Broker

Install:

```powershell
winget install --id EclipseFoundation.Mosquitto -e
```

Edit broker config:

```powershell
notepad "C:\Program Files\mosquitto\mosquitto.conf"
```

Use:

```conf
per_listener_settings false
allow_anonymous true
persistence false
listener 1883 0.0.0.0
```

Restart service (Administrator shell):

```powershell
net stop mosquitto
net start mosquitto
```

Verify:

```powershell
Test-NetConnection 127.0.0.1 -Port 1883
Test-NetConnection 192.168.2.21 -Port 1883
```

Both should return `TcpTestSucceeded : True`.

## 5) Install ESPHome (Recommended Command Style)

Use `uvx` to avoid local protobuf/version conflicts:

```powershell
uvx esphome version
```

If needed, first install uv:

```powershell
winget install --id Astral.UV -e
```

## 6) Sensor YAML (Q129 DHT11)

Use `esphome/higrow-kitchen-basil.yaml` from this repo. It is configured for:

- `POWER_CTRL` on `GPIO4` forced on at boot
- DHT11 on `GPIO16`
- BH1750 on I2C (`GPIO25` SDA, `GPIO26` SCL)
- Soil ADC on `GPIO32`
- Battery ADC on `GPIO33`
- MQTT publish every `30s` to:
  - `plants/kitchen/basil/sensors`

Validate config:

```powershell
uvx esphome config .\esphome\higrow-kitchen-basil.yaml
```

## 7) Compile and Upload Firmware

First flash over USB:

```powershell
uvx esphome run .\esphome\higrow-kitchen-basil.yaml --device COM6
```

Replace `COM6` with your actual port.

Subsequent OTA flash:

```powershell
uvx esphome run .\esphome\higrow-kitchen-basil.yaml --device 192.168.2.174
```

Replace with sensor IP.

## 8) Verify Sensor MQTT Output

Install Mosquitto clients if needed, then:

```powershell
mosquitto_sub -h 192.168.2.21 -p 1883 -t "plants/kitchen/basil/sensors" -v
```

Expected payload shape:

```json
{"moisture": 35.2, "temperature": 21.3, "humidity": 48, "light": 420.5, "battery": 3.92}
```

All values must be numeric for backend ingestion.

## 9) Calibration

### Moisture Calibration

1. Dry probe in air, read `soil_raw` voltage (example: `2.85V`)
2. Put probe in water/saturated soil, read `soil_raw` (example: `1.50V`)
3. Set values in YAML moisture lambda:

```cpp
const float dry_value = 2.85;
const float wet_value = 1.50;
```

### Temperature Offset (DHT11)

DHT11 often runs warm on-board. Set an offset filter under temperature:

```yaml
filters:
  - offset: -9.0
```

Tune against a trusted room thermometer.

### Light Calibration

Use centralized substitution:

```yaml
substitutions:
  light_calibration_factor: "1.0"
```

Increase/decrease based on comparison to expected room lux.

## 10) Run Backend and Dashboard

Backend:

```powershell
uv run python -m backend.main
```

Dashboard:

```powershell
uv run python -m backend.dashboard
```

Open:

- <http://127.0.0.1:5000>

## 11) Dashboard Usage

- Device tabs are built from `location/plant_name`
- Health status uses plant profile thresholds
- Graphs show moisture, temperature, humidity, light, battery
- Profile dropdown stores per-device assignment in DB

## 12) Reboot Auto-Start (Optional, Recommended)

Create startup scripts in project root:

- `start_backend.cmd`
- `start_dashboard.cmd`

They should run venv python directly (not `uv`) for SYSTEM tasks:

```cmd
"D:\Python\PlantManager\.venv\Scripts\python.exe" -m backend.main
"D:\Python\PlantManager\.venv\Scripts\python.exe" -m backend.dashboard
```

Create tasks (Administrator shell):

```powershell
schtasks /Create /TN "PlantManager-Backend" /SC ONSTART /RU SYSTEM /TR "D:\Python\PlantManager\start_backend.cmd" /F
schtasks /Create /TN "PlantManager-Dashboard" /SC ONSTART /RU SYSTEM /TR "D:\Python\PlantManager\start_dashboard.cmd" /F
```

Check status:

```powershell
schtasks /Query /TN "PlantManager-Backend" /V /FO LIST
schtasks /Query /TN "PlantManager-Dashboard" /V /FO LIST
```

`Last Result: 267009` means "currently running" for long-lived processes.

## 13) Health Checks

Broker:

```powershell
netstat -ano | findstr :1883
```

Dashboard:

```powershell
netstat -ano | findstr :5000
```

Backend logs: check for `Connected to MQTT broker` and `Reading - ...`

## 14) Common Issues

- `null` values in payload -> backend rejects reading
- MQTT works on IP but not localhost -> listener binding mismatch
- DHT read fails -> wrong pin/model or sensor power off
- ESPHome CLI weird errors -> prefer `uvx esphome ...`
- Scheduled task `Last Result: 1` -> command path/env issue (use full venv python path)

## 15) Official Hardware Reference

The board/vendor pin hints and firmware repo are here:

- [Xinyuan-LilyGO/LilyGo-HiGrow](https://github.com/Xinyuan-LilyGO/LilyGo-HiGrow)

This project uses those references for pin mapping, but applies stricter calibration and payload validation for reliable backend integration.
