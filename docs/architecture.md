# System Architecture

Classic Orchard is designed as a **Modular Monolith** on **Django 5.2 LTS**, delivering strict multi-tenant data isolation, transactional financial integrity, agro-meteorological intelligence, and a versioned OpenAPI 3.1 REST layer from a single maintainable codebase.

---

## 1. Architectural Principles

1. **Tenant Isolation by Construction** — Every domain entity belongs to a `Farm`. Web requests resolve the active tenant via `ActiveFarmMiddleware` (`website/middleware.py`), while API requests resolve it via `_resolve_api_tenant` (`website/api.py`) using either the `X-Farm-ID` header or the user's primary active membership. Cross-tenant object access deterministically fails with `404` or `403`.
2. **Thin Views, Fat Service Layer** — Business invariants (tenant onboarding, atomic ledger balance updates, dashboard KPI aggregation, spatially cached climate telemetry, and audit logging) live in `website/services.py` and are shared identically between Django HTML views and Django Ninja REST endpoints.
3. **Exact Decimal Accounting** — All currency values, salaries, budgets, and yields use `DecimalField`. Binary floating-point types are never used for financial state.
4. **Defense-in-Depth Authentication** — Passwords, reset tokens, and API keys are never stored in plaintext. Reset tokens and API keys are hashed with SHA-256 and compared via constant-time digests.

---

## 2. Domain Data Model

```mermaid
erDiagram
    User ||--o{ FarmMembership : "holds"
    User ||--o{ APIToken : "owns"
    User ||--o| Profile : "has"
    Farm ||--o{ FarmMembership : "grants"
    Farm ||--o{ Parcel : "contains"
    Farm ||--o{ Worker : "employs"
    Farm ||--o{ Project : "runs"
    Farm ||--o{ Product : "grows"
    Farm ||--o{ Tools : "stocks"
    Farm ||--o{ Card : "holds"
    Farm ||--o{ FinancialTransaction : "records"
    Farm ||--o{ OrchardAlert : "triggers"
    Farm ||--o{ ActivityLog : "audits"
    Farm ||--o{ IoTDevice : "connects"
    Farm ||--o{ AutomationRule : "automates"
    Farm ||--o{ ActuatorCommand : "dispatches"
    Farm ||--o{ AgentRun : "audits_ai"
    Farm ||--o{ AgentActionProposal : "queues_hitl"
    Parcel ||--o{ Project : "hosts"
    Parcel ||--o{ Product : "produces"
    Parcel ||--o{ IoTDevice : "monitors"
    IoTDevice ||--o{ SensorReading : "streams"
    IoTDevice ||--o{ ActuatorCommand : "executes"
    AgentRun ||--o{ AgentActionProposal : "proposes"
    Worker }o--o{ Project : "assigned"
    Card ||--o{ FinancialTransaction : "balances"
```

### Core Entities

| App | Model | Responsibility |
| :--- | :--- | :--- |
| `account` | `Profile` | Stores SHA-256 hashed, single-use, time-expiring password reset tokens (`forget_password_token`, `token_expires_at`). |
| `account` | `APIToken` | Stores SHA-256 hashed Bearer tokens (`orch_...`) with prefix display, revocation (`is_active`), and `last_used_at` tracking. |
| `website` | `Farm` | Tenant root workspace storing name, Unicode-safe slug, optional region, global coordinates, area (ha), currency (`IRT`/`IRR`/`USD`/`EUR`), plan (`free`/`pro`/`enterprise`), and monthly budget cap. |
| `website` | `FarmMembership` | Unique `(farm, user)` join table implementing 5-role RBAC. |
| `website` | `Parcel` | Land block/parcel with primary crop, area, tree count, irrigation method (`drip`, `flood`, `sprinkler`, `rainfed`), and soil notes. |
| `website` | `Worker` | Field worker record with phone string preservation (retains leading zeros), skill, daily wage (`Decimal`), availability, and last collaboration date. |
| `website` | `Project` | Operational task (spraying, pruning, harvest, fertilizing, maintenance, other) linked to a parcel and assigned workers, tracking hours, budget, and `0–100%` completion. |
| `website` | `Product` / `Tools` | Crop yield tracking and machinery inventory linked to status lookup tables. |
| `website` | `Card` | PCI-safe bank account record: on save, full card numbers are automatically stripped and stored exclusively as `•••• •••• •••• <last4>` plus `card_last4`. |
| `website` | `FinancialTransaction` | Immutable income/expense ledger entries linked optionally to a `Card`, `Project`, or `Product`. |
| `website` | `OrchardAlert` / `ActivityLog` | Operational reminders (`info`, `success`, `warning`, `danger`) and tenant-scoped audit trail. |
| `iot` | `IoTDevice` | Physical or digital-twin sensor/actuator node authenticated via SHA-256 hashed `X-Device-Key` (`iot_...`), tracking protocol, battery, and RSSI. |
| `iot` | `SensorReading` | Time-series indexed telemetry packet (soil moisture, soil/air temp, RH, EC, pH, leaf wetness, water flow). |
| `iot` | `AutomationRule` | Threshold trigger with cooldown and frost-lock (`≤ 1.5 °C`) safety interlock supporting alerts, HITL AI proposals, or valve commands. |
| `iot` | `ActuatorCommand` | Audited valve/pump command queue supporting edge polling (`pending` → `dispatched`) and hardware ACK (`executed`/`failed`/`cancelled`). |
| `agent` | `AgentRun` | Persisted ReAct execution record storing goal, mode, engine (`gemini`/`openai`/`neuro_symbolic`), confidence, latency, executive synthesis, and tool execution trace. |
| `agent` | `AgentActionProposal` | Human-in-the-Loop (HITL) proposal (`actuator_command`, `schedule_operation`, `create_alert`) gated by explicit RBAC-checked approval before atomic execution. |

---

## 3. Multi-Tenancy & RBAC Matrix

Tenant resolution executes automatically on every authenticated request:

- **Web (`website/middleware.py`)**: `ActiveFarmMiddleware` binds `request.active_farm`, `request.farm_membership`, and `request.farm_memberships` using the session key `active_farm_id`. Attempting to switch to a farm without an active `FarmMembership` returns `403 Forbidden`.
- **REST API (`website/api.py`)**: `_resolve_api_tenant` inspects the optional `X-Farm-ID` request header and validates active membership; spoofing an unauthorized `X-Farm-ID` returns `403 Forbidden`.
- **Auto-Provisioning**: Signing up via `account:signup` automatically provisions an isolated `Farm` workspace with `Owner` membership and baseline lookup statuses (`ensure_user_has_farm`).

### Role Permission Matrix (`FarmMembership`)

| Capability | `owner` | `manager` | `agronomist` | `accountant` | `worker` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| View dashboard, registers, ledger, weather, IoT telemetry & AI runs | ✅ | ✅ | ✅ | ✅ | ✅ |
| `can_manage_operations` (Parcels, Workers, Operations, IoT Devices/Rules/Valves, **Approve/Reject AI HITL Proposals**) | ✅ | ✅ | ✅ | ❌ | ❌ |
| `can_manage_finance` (Bank Cards, Ledger Transactions, Financial Mutations) | ✅ | ✅ | ❌ | ✅ | ❌ |
| `can_manage_farm` (Farm Settings, Coordinates, Team RBAC Invites) | ✅ | ✅ | ❌ | ❌ | ❌ |
| Issue / Revoke personal API Tokens | ✅ | ✅ | ✅ | ✅ | ✅ |

---

## 4. Atomic Financial Ledger & PCI Safety

All financial entries are processed through `create_financial_transaction()` in `website/services.py`:

1. **Cross-Tenant Guard**: Explicitly verifies that any linked `card`, `project`, or `product` shares `farm_id == farm.id`.
2. **Atomic Balance Update**: Decorated with `@transaction.atomic`, creating the `FinancialTransaction` row and adjusting `Card.budget` via a database-level `F("budget") + delta` expression (eliminating lost-update race conditions under concurrency).
3. **Audit Logging**: Appends a localized entry to `ActivityLog` within the same transaction.
4. **PCI-Safe Card Masking**: `Card.save()` strips all non-digit characters, extracts only the final 4 digits (`card_last4`), and overwrites `card_number` with `•••• •••• •••• XXXX` before persistence.

---

## 5. Agro-Climate, Precision Agronomy (IoT) & Agentic AI

- **Agro-Climate Spatial Caching (`website/services.py`)**: `fetch_farm_weather(farm)` caches OpenWeatherMap telemetry by `0.01°` grid cell + language (`orchard_weather_cell_{lat}_{lon}_{owm_lang}_v3`) for 15 minutes with offline graceful fallback, daily GDD (`base 10 °C`), frost status, and `15 km/h` spraying advisories.
- **IoT & FAO-56 Precision Physics (`iot/agronomy.py`, `iot/services.py`)**: Computes Tetens canopy VPD, FAO-56 Hargreaves $ET_0$, per-parcel $ET_c$ and moisture-deficit irrigation sizing (capped at 120 min), Mills-inspired fungal risk index, EC/pH root-zone health, and cooldown + frost-lock automation rules. See [docs/iot.md](iot.md).
- **Hybrid Agentic AI Copilot (`agent/providers.py`, `agent/tools.py`, `agent/services.py`)**: Executes a multi-step ReAct loop over 7 tenant-scoped tools with Gemini, OpenAI/Ollama, or the zero-key Neuro-Symbolic engine, strictly queuing every mutating recommendation into a Human-in-the-Loop approval gate. See [docs/agentic-ai.md](agentic-ai.md).

---

## 6. Security Controls

| Threat Vector | Mitigation Implemented |
| :--- | :--- |
| Duplicate-email authentication bypass | `EmailOrUsernameBackend` (`account/backends.py`) iterates matching active accounts and requires `user.check_password(password)` before authenticating. |
| IDOR password reset takeover | `reset_password_view` (`account/views.py`) resolves the user exclusively from the SHA-256 hash of the URL token; tampered POST fields (such as `user_id`) are ignored. |
| Token replay or DB leak | Password reset tokens, user `APIToken` keys, and hardware `X-Device-Key` credentials are stored exclusively as SHA-256 digests (`hmac.compare_digest` / indexed hash lookup). |
| User enumeration on password reset | `forget_password_view` always returns an identical generic confirmation message regardless of account existence. |
| Logout CSRF | `logout_view` enforces `@require_POST` with CSRF protection (`405 Method Not Allowed` on `GET`). |
| Cross-tenant data leakage | All web/API/tool querysets filter strictly by `farm=active_farm`; direct PK lookups use `get_object_or_404(..., farm=farm)`. |
| Unsupervised AI physical actuation | ReAct tools can only create `PENDING` `AgentActionProposal` records; valve dispatch and operation creation require explicit RBAC-checked human approval (`can_manage_operations`) and frost-lock safety validation. |
