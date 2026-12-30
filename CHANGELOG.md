# Changelog

All notable changes to **Classic Orchard** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [2.0.0] — 2026-12-30

Major commercial platform release transforming the original Django agricultural dashboard into a world-class, multi-tenant SaaS with **IoT & Precision Agriculture**, a **Hybrid Agentic AI Agronomy Copilot**, **9-language BiDi localization**, **ancient Persian & medieval SIL OFL 1.1 typography**, and hardened production infrastructure.

### Added

- **Multi-Tenant SaaS & RBAC (`website`, `account`)**
  - Isolated `Farm` workspaces with 5-role RBAC (`Owner`, `Operations Manager`, `Agronomist`, `Accountant`, `Field Worker`) enforced via `ActiveFarmMiddleware` and API tenant scoping (`X-Farm-ID`).
  - Expanded agricultural domain models: `Parcel`, `Worker`, `Project`, `Product`, `Tools`, PCI-safe `Card` (last-4 masking), atomic `FinancialTransaction` ledger (`@transaction.atomic` + `DecimalField`), `OrchardAlert`, and `ActivityLog`.
  - OpenAPI 3.1 REST API (`/api/v1/*`, Swagger UI at `/api/docs`) built with Django Ninja and Pydantic v2, authenticated by SHA-256 hashed Bearer `APIToken` keys and Django sessions.
- **IoT & Precision Agriculture Observatory (`iot`, `/iot/`, `/api/v1/iot/*`)**
  - Zero-trust hardware device provisioning with SHA-256 hashed `X-Device-Key` (`iot_...`) authentication for HTTPS webhooks, LoRaWAN gateways, and the bundled MQTT edge bridge ([`scripts/mqtt_bridge.py`](scripts/mqtt_bridge.py)).
  - Deterministic agronomy physics engine (`iot/agronomy.py`): Tetens canopy VPD, FAO-56 Hargreaves $ET_0$, per-parcel $ET_c$ & moisture-deficit irrigation sizing (120-minute safety cap), Mills-inspired fungal disease risk index, and root-zone EC/pH health classifier.
  - Safety-guarded `AutomationRule` engine with cooldown timers and **Frost-Lock protection** (blocks irrigation actuation when `air_temp_c <= 1.5 °C`), closed-loop `ActuatorCommand` polling/ACK lifecycle, and a one-click Digital Twin Simulator.
- **Hybrid Agentic AI Agronomy Copilot (`agent`, `/copilot/`, `/api/v1/agent/*`)**
  - Tri-engine hybrid ReAct architecture supporting **Google Gemini** (`functionDeclarations`), **OpenAI-Compatible / Local Ollama** (`tools`), and a built-in zero-key **Neuro-Symbolic Precision Agronomy Engine** with automatic graceful failover.
  - 7 tenant-scoped ReAct tools covering telemetry perception, FAO-56 water balance, finances, workforce, and action proposals.
  - Strict **Human-in-the-Loop (HITL)** governance: AI runs never directly actuate valves or write schedules; every proposal requires explicit RBAC-checked (`can_manage_operations`) operator approval and is logged in an immutable decision audit table.
- **Classic Persian Heritage UI, Artwork & 9-Language i18n**
  - Bespoke Vanilla CSS design system (`statics/css/classic-orchard.css`) with warm parchment day mode, deep cypress night mode (*Shab-e-Bagh*), and ancient Iranian garden artworks.
  - Full 9-language localization (`fa`, `en`, `ar`, `de`, `fr`, `nl`, `zh-hans`, `ja`, `ko`) with 864 validated gettext entries per non-English catalog, automatic RTL/LTR mirroring, locale-aware numerals, and native calendars.
  - 100% open-source **SIL OFL 1.1** ancient Persian & medieval manuscript typography: self-hosted **Amiri** + **Parastoo VF** (`fa`), self-hosted **Amiri** + **Mikhak VF** (`ar`), **Cormorant Garamond** + **Source Sans 3** (`en`/`de`/`fr`/`nl`), and classical CJK serifs (`ZCOOL XiaoWei`, `Shippori Mincho`, `Gowun Batang`).
- **Production Infrastructure, CI & English Documentation Suite**
  - Upgraded to **Django 5.2 LTS** with split dev/prod settings, WhiteNoise compressed static assets, multi-stage `Dockerfile` (non-root user), and `docker-compose.yml` (PostgreSQL 16 + Redis 7).
  - Automated test suite (26 tests across `account`, `website`, `iot`, `agent`) and GitHub Actions `Commercial CI` workflow (`.github/workflows/ci.yml`).
  - Complete English engineering documentation (`README.md`, `docs/architecture.md`, `docs/iot.md`, `docs/agentic-ai.md`, `docs/api.md`, `docs/deployment.md`, `docs/i18n.md`, `CONTRIBUTING.md`, `SECURITY.md`) plus Persian guide (`README.fa.md`).

### Security

- Fixed duplicate-email authentication bypass in `EmailOrUsernameBackend`.
- Eliminated IDOR password reset vulnerability via SHA-256 single-use time-expiring tokens (`Profile.issue_reset_token`) and generic anti-enumeration responses.
- Enforced CSRF-protected `POST`-only logout (`405 Method Not Allowed` on `GET`).
- Added PCI-safe card masking on save (retains only final 4 digits) and strict cross-tenant guards on all web views, REST endpoints, IoT webhooks, and AI ReAct tools.

### Changed

- White-labeled and generalized default farm fields, footers, and global coordinates for multi-tenant commercial deployment.

[2.0.0]: https://github.com/mjavadzare/agriculture-dashboard/releases/tag/v2.0.0
