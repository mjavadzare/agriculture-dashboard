# REST API v1 Reference

Classic Orchard exposes a versioned **OpenAPI 3.1** REST API built with **Django Ninja** and **Pydantic v2** for mobile clients (iOS/Android/Flutter), Progressive Web Apps, and third-party agricultural integrations.

- **Base URL:** `/api/v1`
- **Interactive Swagger UI:** `/api/docs`
- **OpenAPI JSON Schema:** `/api/openapi.json`

---

## Authentication

All endpoints except `/api/v1/health` require authentication via one of two mechanisms:

1. **Bearer API Token (Recommended for mobile & scripts)**
   - Generate a token in the web UI under **Farm, Team & API** (`/settings/`).
   - Tokens use the format `orch_<random>` and are displayed **once** at creation; only their SHA-256 hash is persisted in `account.APIToken`.
   - Pass the token in the `Authorization` header:
     ```http
     Authorization: Bearer orch_your_token_here
     ```
2. **Django Session Cookie** — Automatically supported for authenticated browser sessions (including live requests inside `/api/docs`).

---

## Multi-Tenant Scoping (`X-Farm-ID`)

If a user belongs to multiple orchards (`Farm`), include the optional `X-Farm-ID` header to target a specific workspace:

```http
X-Farm-ID: 1
```

- If `X-Farm-ID` is omitted, the API resolves the user's primary active farm (ordered by membership `joined_at`).
- Passing an invalid non-integer value returns `400 Bad Request`.
- Passing a farm ID for which the user has no active `FarmMembership` returns `403 Forbidden`.

---

## Endpoint Reference

### System & Workspaces

| Method | Path | Auth | Permission | Description |
| :--- | :--- | :---: | :--- | :--- |
| `GET` | `/api/v1/health` | Public | — | Health check returning `{"status": "ok", "service": "classic-orchard-api", "version": "1.0.0"}`. |
| `GET` | `/api/v1/farms` | Required | Any member | Lists all active orchard workspaces accessible to the authenticated user along with their role. |
| `GET` | `/api/v1/dashboard/summary` | Required | Any member | Live KPI totals (`monthly_expense`, `annual_income`, `net_balance`, worker/project/parcel counts) and chart series. |
| `GET` | `/api/v1/weather` | Required | Any member | Spatially cached weather telemetry, `daily_gdd`, `wind_kmh`, `frost_status`, and `spraying_advisory`. |

### Land Parcels

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/parcels` | Any member | List all parcels belonging to the active farm. |
| `POST` | `/api/v1/parcels` | `can_manage_operations` | Create a new parcel (`201 Created`). |
| `DELETE` | `/api/v1/parcels/{parcel_id}` | `can_manage_operations` | Delete a parcel (`204 No Content`). |

### Workforce

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/workers` | Any member | List all workers in the active farm. |
| `POST` | `/api/v1/workers` | `can_manage_operations` | Register a worker (`201 Created`). |
| `PATCH` | `/api/v1/workers/{worker_id}` | `can_manage_operations` | Partially update worker fields (`name`, `skill`, `salary`, `phone`, `status`). |
| `DELETE` | `/api/v1/workers/{worker_id}` | `can_manage_operations` | Remove a worker (`204 No Content`). |

### Operations & Projects

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/projects` | Any member | List orchard operations/projects. |
| `POST` | `/api/v1/projects` | `can_manage_operations` | Create an operation (`completion` must be `0..100`, optional `parcel_id` & `member_ids`). |
| `PATCH` | `/api/v1/projects/{project_id}` | `can_manage_operations` | Partially update an operation. |
| `DELETE` | `/api/v1/projects/{project_id}` | `can_manage_operations` | Delete an operation (`204 No Content`). |

### Inventory (Products & Equipment)

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/products` | Any member | List registered crops/products with status and yield forecast. |
| `POST` | `/api/v1/products` | `can_manage_operations` | Create a crop/product (`201 Created`). |
| `GET` | `/api/v1/tools` | Any member | List equipment and machinery inventory. |
| `POST` | `/api/v1/tools` | `can_manage_operations` | Add equipment inventory (`201 Created`). |

### Financial Ledger

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/transactions` | Any member | List up to the latest 100 ledger transactions for the active farm. |
| `POST` | `/api/v1/transactions` | `can_manage_finance` | Atomically record an `income` or `expense` transaction (`amount > 0`) and adjust any linked `card_id` balance (`201 Created`). |

### IoT & Precision Agriculture (`/api/v1/iot/*`)

User-authenticated tenant management endpoints (Bearer `APIToken` or Django session):

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/iot/devices` | Any member | List active IoT field sensors and smart irrigation controllers. |
| `POST` | `/api/v1/iot/devices` | `can_manage_operations` | Provision a new IoT device and return its one-time `raw_device_key` (`iot_...`, `201 Created`). |
| `GET` | `/api/v1/iot/analytics` | Any member | Live FAO-56 $ET_0$, canopy VPD, per-parcel $ET_c$ irrigation plans, disease risk, EC/pH, and telemetry chart series. |
| `POST` | `/api/v1/iot/simulate` | `can_manage_operations` | Run the digital-twin telemetry simulator to bootstrap sensors and live readings. |
| `GET` | `/api/v1/iot/rules` | Any member | List configured safety-guarded automation rules. |
| `POST` | `/api/v1/iot/rules` | `can_manage_operations` | Create a threshold automation rule (`201 Created`). |
| `GET` | `/api/v1/iot/commands` | Any member | List the latest 50 audited valve/pump actuator commands. |
| `POST` | `/api/v1/iot/commands` | `can_manage_operations` | Manually queue an actuator command (`201 Created`). |

Hardware edge-node endpoints authenticated exclusively via **`X-Device-Key: iot_...`** (see [docs/iot.md](iot.md)):

| Method | Path | Auth | Description |
| :--- | :--- | :---: | :--- |
| `POST` | `/api/v1/iot/telemetry` | `X-Device-Key` | Stream a live sensor reading packet, update device health, and evaluate automation rules (`201 Created`). |
| `GET` | `/api/v1/iot/commands/pending` | `X-Device-Key` | Poll pending actuator commands queued for this device and mark them `dispatched`. |
| `POST` | `/api/v1/iot/commands/{command_id}/ack` | `X-Device-Key` | Acknowledge command completion (`executed`, `failed`, or `cancelled`). |

### Agentic AI Agronomy Copilot (`/api/v1/agent/*`)

See [docs/agentic-ai.md](agentic-ai.md) for hybrid LLM provider setup and tool schemas.

| Method | Path | Permission | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/agent/status` | Any member | Active reasoning provider (`gemini`, `openai`, `neuro_symbolic`), model name, and pending HITL proposal count. |
| `GET` | `/api/v1/agent/runs` | Any member | List the latest 20 persisted `AgentRun` executions with ReAct tool traces and proposals. |
| `POST` | `/api/v1/agent/runs` | Any member | Launch a new ReAct orchard inspection (`mode`: `copilot` or `audit_only`, `201 Created`). |
| `POST` | `/api/v1/agent/proposals/{proposal_id}/approve` | `can_manage_operations` | Atomically approve and execute a pending HITL proposal (queues `ActuatorCommand`, creates `Project`, or publishes `OrchardAlert`). |
| `POST` | `/api/v1/agent/proposals/{proposal_id}/reject` | `can_manage_operations` | Reject a pending HITL proposal with audit attribution. |

---

## Code Examples

### `curl` — List Accessible Farms & Create a Parcel

```bash
export API_TOKEN="orch_your_token_here"
export BASE_URL="http://127.0.0.1:8000"

# 1. List workspaces
curl -sS "$BASE_URL/api/v1/farms" \
  -H "Authorization: Bearer $API_TOKEN" | jq

# 2. Create a land parcel inside Farm #1
curl -sS -X POST "$BASE_URL/api/v1/parcels" \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "X-Farm-ID: 1" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "North Block — Gala Apples",
    "crop_type": "Gala Apple",
    "area_hectares": "2.40",
    "tree_count": 620,
    "irrigation_type": "drip",
    "soil_type": "Fertile loam"
  }' | jq
```

### `curl` — Record an Atomic Financial Transaction

```bash
curl -sS -X POST "$BASE_URL/api/v1/transactions" \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "X-Farm-ID: 1" \
  -H "Content-Type: application/json" \
  -d '{
    "tx_type": "income",
    "category": "sale",
    "title": "Autumn Harvest Batch #1",
    "amount": "15000000",
    "card_id": 1,
    "notes": "Delivered to cold storage"
  }' | jq
```

### Python (`requests`) — Fetch Live Dashboard Summary & Weather

```python
import requests

BASE_URL = "http://127.0.0.1:8000"
HEADERS = {
    "Authorization": "Bearer orch_your_token_here",
    "X-Farm-ID": "1",
    "Accept-Language": "en",
}

summary = requests.get(f"{BASE_URL}/api/v1/dashboard/summary", headers=HEADERS, timeout=10)
summary.raise_for_status()
print("Net balance:", summary.json()["net_balance"])

weather = requests.get(f"{BASE_URL}/api/v1/weather", headers=HEADERS, timeout=10)
weather.raise_for_status()
print("Advisory:", weather.json()["spraying_advisory"])
```

---

## Error Responses

| HTTP Status | Meaning |
| :--- | :--- |
| `400 Bad Request` | Invalid `X-Farm-ID` header, invalid `tx_type`, non-positive `amount`, or out-of-range `completion`. |
| `401 Unauthorized` | Missing, malformed, or revoked Bearer token / unauthenticated session. |
| `403 Forbidden` | Unauthorized `X-Farm-ID` tenant access or insufficient RBAC role permission. |
| `404 Not Found` | Requested resource does not exist within the active farm tenant. |
| `422 Unprocessable Entity` | Pydantic v2 request payload schema validation failure. |
