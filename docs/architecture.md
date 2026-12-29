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
    Parcel ||--o{ Project : "hosts"
    Parcel ||--o{ Product : "produces"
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

---

## 3. Multi-Tenancy & RBAC Matrix

Tenant resolution executes automatically on every authenticated request:

- **Web (`website/middleware.py`)**: `ActiveFarmMiddleware` binds `request.active_farm`, `request.farm_membership`, and `request.farm_memberships` using the session key `active_farm_id`. Attempting to switch to a farm without an active `FarmMembership` returns `403 Forbidden`.
- **REST API (`website/api.py`)**: `_resolve_api_tenant` inspects the optional `X-Farm-ID` request header and validates active membership; spoofing an unauthorized `X-Farm-ID` returns `403 Forbidden`.
- **Auto-Provisioning**: Signing up via `account:signup` automatically provisions an isolated `Farm` workspace with `Owner` membership and baseline lookup statuses (`ensure_user_has_farm`).

### Role Permission Matrix (`FarmMembership`)

| Capability | `owner` | `manager` | `agronomist` | `accountant` | `worker` |
| :--- | :---: | :---: | :---: | :---: | :---: |
| View dashboard, registers, ledger, weather & alerts | ✅ | ✅ | ✅ | ✅ | ✅ |
| `can_manage_operations` (Parcels, Workers, Operations, Crops, Equipment) | ✅ | ✅ | ✅ | ❌ | ❌ |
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

## 5. Agro-Climate Intelligence & Spatial Caching

`fetch_farm_weather(farm)` in `website/services.py` provides hyperlocal meteorological insights:

- **Spatial & Language Cache Key**: Coordinates are rounded to `0.01°` (~1.1 km grid cell) and combined with the mapped OpenWeatherMap language code (`orchard_weather_cell_{lat}_{lon}_{owm_lang}_v3`) for 15 minutes (`900s`), minimizing external API quota usage across neighboring farms while avoiding cross-language cache leakage.
- **Graceful Fallback**: If `openweather_apikey` is unset or the upstream service is unreachable, the service degrades gracefully to a labeled baseline climate payload rather than crashing.
- **Growing Degree Days (GDD)**: Computed daily using standard temperate orchard phenology (base temperature 10 °C):
  $$\text{GDD}_{\text{daily}} = \max\!\left(0,\; \frac{T_{\max} + T_{\min}}{2} - 10\right)$$
- **Decision Advisories**:
  - **Frost Risk**: `Frost Warning` ($T_{\min} \le 0^\circ\text{C}$), `Overnight Watch` ($0^\circ\text{C} < T_{\min} \le 3^\circ\text{C}$), `Safe` ($T_{\min} > 3^\circ\text{C}$).
  - **Spraying Wind Threshold**: Flags spraying unsafe when wind speed exceeds `15 km/h` (converted from `m/s * 3.6`) with locale-formatted speed values.

---

## 6. Security Controls

| Threat Vector | Mitigation Implemented |
| :--- | :--- |
| Duplicate-email authentication bypass | `EmailOrUsernameBackend` (`account/backends.py`) iterates matching active accounts and requires `user.check_password(password)` before authenticating. |
| IDOR password reset takeover | `reset_password_view` (`account/views.py`) resolves the user exclusively from the SHA-256 hash of the URL token; tampered POST fields (such as `user_id`) are ignored. |
| Token replay or DB leak | Password reset tokens expire after 1 hour (`Profile.issue_reset_token`), are stored as SHA-256 digests, and are cleared immediately upon use. |
| User enumeration on password reset | `forget_password_view` always returns an identical generic confirmation message regardless of account existence. |
| Logout CSRF | `logout_view` enforces `@require_POST` with CSRF protection (`405 Method Not Allowed` on `GET`). |
| Cross-tenant data leakage | All web/API querysets filter strictly by `farm=active_farm`; direct PK lookups use `get_object_or_404(..., farm=farm)`. |
