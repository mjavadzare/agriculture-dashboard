# IoT & Precision Agriculture Guide

Classic Orchard includes a first-class **IoT & Precision Agriculture Observatory** (`iot` app, `/iot/`, and `/api/v1/iot/*`) engineered to bridge physical orchard hardware (ESP32, Arduino, LoRaWAN gateways, and MQTT brokers) with deterministic **FAO-56 precision agronomy physics** and **safety-guarded closed-loop irrigation control**.

---

## 1. Architecture & Telemetry Data Flow

```mermaid
flowchart LR
    ESP["ESP32 / Soil Probe / Leaf Station"] -->|HTTPS POST + X-Device-Key| API["/api/v1/iot/telemetry"]
    LoRa["LoRaWAN Gateway (TTN / ChirpStack)"] -->|MQTT Publish| Bridge["scripts/mqtt_bridge.py"]
    Bridge -->|HTTPS POST + X-Device-Key| API

    subgraph Platform["Classic Orchard — IoT Engine (iot app)"]
        API --> Ingest["ingest_sensor_reading()"]
        Ingest --> DB[("SensorReading Time-Series")]
        Ingest --> Rules["evaluate_automation_rules()\n(Cooldown + Frost-Lock <= 1.5 °C)"]
        DB --> Physics["iot/agronomy.py\n(VPD · FAO-56 ET0/ETc · Disease · EC/pH)"]
        Rules -->|Alert / HITL Proposal / Valve Cmd| Queue[("ActuatorCommand Queue")]
    end

    Valve["Smart Drip Valve / Pump Controller"] -->|GET /commands/pending| Queue
    Valve -->|POST /commands/{id}/ack| Queue
```

---

## 2. Zero-Trust Hardware Provisioning (`X-Device-Key`)

Every hardware node or irrigation actuator is provisioned inside an isolated `Farm` tenant (either via the **IoT Observatory** web UI at `/iot/` or via `POST /api/v1/iot/devices`).

1. Provisioning generates a cryptographically secure one-time key prefixed with `iot_` (`IoTDevice.provision()`).
2. Only the **SHA-256 hex digest** (`api_key_hash`) and a short display prefix (`key_prefix`) are stored in the database; the raw key is revealed once at provisioning time.
3. Hardware devices authenticate exclusively via the `X-Device-Key` HTTP header — completely decoupled from human user sessions and Bearer `APIToken` credentials.
4. Deactivating or deleting a device immediately revokes its hardware key.

---

## 3. Telemetry Ingestion Webhook & Edge Protocol Examples

### HTTPS REST Webhook (`POST /api/v1/iot/telemetry`)

Any field sensor with Wi-Fi, LTE/NB-IoT, or gateway connectivity can stream readings directly:

```bash
curl -sS -X POST "https://your-domain.example/api/v1/iot/telemetry" \
  -H "X-Device-Key: iot_your_provisioned_device_key" \
  -H "Content-Type: application/json" \
  -d '{
    "soil_moisture_pct": 26.5,
    "soil_temp_c": 16.2,
    "air_temp_c": 21.4,
    "air_humidity_pct": 48.0,
    "soil_ec_ds_m": 1.45,
    "soil_ph": 6.85,
    "leaf_wetness_pct": 18.0,
    "water_flow_lpm": 0.0,
    "battery_pct": 89,
    "signal_rssi": -71
  }' | jq
```

**Response (`201 Created`):**

```json
{
  "reading_id": 42,
  "device_id": 1,
  "recorded_at": "2026-12-29T19:53:00Z",
  "triggered_rules": ["Low Soil Moisture Drought Guard"]
}
```

### MQTT Gateway Bridge (`scripts/mqtt_bridge.py`)

For field fleets connected over **Mosquitto**, **EMQX**, **The Things Network (TTN)**, or **ChirpStack**, run the included edge bridge script:

```bash
pip install paho-mqtt requests

export ORCHARD_API_BASE="https://your-domain.example"
export MQTT_BROKER_HOST="127.0.0.1"
export MQTT_BROKER_PORT="1883"
export MQTT_TOPIC="orchard/+/telemetry"
export DEVICE_KEY_MAP='{"SOIL-01-A1":"iot_key_for_soil_probe","CLIM-01-B1":"iot_key_for_canopy"}'

python scripts/mqtt_bridge.py
```

Each JSON message published to `orchard/<DEVICE_EUI>/telemetry` is validated against `DEVICE_KEY_MAP` and forwarded securely to `POST /api/v1/iot/telemetry`.

---

## 4. Closed-Loop Actuator Polling & Acknowledgement

Smart irrigation valves, relays, and fertigation pumps pull commands safely without exposing open inbound ports in the field:

```bash
# 1. Valve controller polls for pending commands (marks returned items as "dispatched")
curl -sS "https://your-domain.example/api/v1/iot/commands/pending" \
  -H "X-Device-Key: iot_your_valve_device_key" | jq

# 2. Controller executes valve run and reports completion back to audit log
curl -sS -X POST "https://your-domain.example/api/v1/iot/commands/1/ack" \
  -H "X-Device-Key: iot_your_valve_device_key" \
  -H "Content-Type: application/json" \
  -d '{"status": "executed", "notes": "Delivered 1420 L via Main Drip Line"}' | jq
```

Accepted acknowledgement statuses: `executed`, `failed`, or `cancelled`.

---

## 5. Deterministic Precision Agronomy Physics (`iot/agronomy.py`)

All agronomic KPIs are computed deterministically using peer-reviewed agricultural engineering models (no opaque heuristics):

1. **Vapor Pressure Deficit — Tetens Equation (`compute_vpd_kpa`)**:
   $$e_s(T) = 0.6108 \cdot \exp\!\left(\frac{17.27\,T}{T + 237.3}\right), \qquad \text{VPD} = e_s(T) \cdot \left(1 - \frac{\text{RH}}{100}\right)$$
   Optimal orchard stomatal conductance lies between `0.8` and `1.6 kPa`.

2. **FAO-56 Hargreaves Reference Evapotranspiration (`compute_et0_hargreaves_mm`)**:
   $$ET_0 = 0.0023 \cdot (T_{\text{mean}} + 17.8) \cdot \sqrt{\max(T_{\max} - T_{\min}, 0)} \cdot R_a$$
   where extraterrestrial radiation $R_a$ (mm/day equivalent) is derived from the farm's latitude and day-of-year.

3. **Crop Evapotranspiration ($ET_c$) & Irrigation Sizing (`compute_irrigation_recommendation`)**:
   $$ET_c = K_c \cdot ET_0$$
   - Crop coefficients $K_c$ and irrigation delivery efficiencies (drip `0.90`, sprinkler `0.78`, flood `0.62`, rainfed `1.00`) adjust raw demand per parcel.
   - Root-zone soil moisture deficit below target field capacity (`42%`) is blended with daily $ET_c$ to produce net liters (`recommended_liters`) and valve run duration (`recommended_minutes`), strictly **safety-capped at 120 minutes per cycle**.

4. **Mills-Inspired Fungal Disease Risk Index (`compute_fungal_disease_risk`)**:
   - Combines leaf wetness (`%`), canopy relative humidity (`%`), and optimal fungal incubation temperature (`14–26 °C`) into a normalized `0–100` score (`Low Fungal Risk`, `Moderate Fungal Watch`, `High Fungal Pressure`).

5. **Root-Zone Chemistry Classifier (`classify_soil_chemistry`)**:
   - Evaluates electrical conductivity (`EC` in `dS/m`, optimal `0.6–2.0 dS/m`) and acidity (`pH`, optimal `6.0–7.5`) to flag salinity stress or nutrient lockout.

---

## 6. Safety-Guarded Automation Rules & Frost-Lock Interlock

`AutomationRule` evaluates every incoming `SensorReading` in `evaluate_automation_rules()` (`iot/services.py`):

- **Supported Metrics**: `soil_moisture_pct`, `air_temp_c`, `leaf_wetness_pct`, `soil_ec_ds_m`.
- **Supported Actions**:
  - `create_alert` — Publishes a high-priority `OrchardAlert`.
  - `propose_agent_action` *(recommended default)* — Queues a Human-in-the-Loop `AgentActionProposal` inside the **AI Agronomy Copilot** requiring operator sign-off.
  - `open_valve` — Directly queues an `ActuatorCommand` on the linked valve controller.
- **Built-In Safety Interlocks**:
  - **Cooldown Protection**: Each rule enforces `cooldown_minutes` (`last_triggered_at`) to prevent rapid valve cycling or alert storms.
  - **Frost-Lock Interlock**: Any rule attempting `open_valve` when `air_temp_c <= 1.5 °C` is **automatically blocked** to protect irrigation manifolds and orchard roots from freeze damage.

---

## 7. Digital Twin Simulator

To test dashboards, precision agronomy curves, automation rules, and Agentic AI recommendations without physical hardware attached, click **Simulate Live Telemetry** on `/iot/` (or call `POST /api/v1/iot/simulate`). The digital twin provisions three representative nodes (`SOIL-01-A1`, `CLIM-01-B1`, `VALV-01-V1`), seeds a drought-guard HITL rule, and ingests realistic root-zone and canopy readings.
