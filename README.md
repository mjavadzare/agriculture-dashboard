# Classic Orchard — Multi-Tenant Agricultural & Orchard Management Platform

<p align="left">
  <a href="https://github.com/mjavadzare/agriculture-dashboard/actions/workflows/ci.yml">
    <img src="https://github.com/mjavadzare/agriculture-dashboard/actions/workflows/ci.yml/badge.svg" alt="Commercial CI" />
  </a>
  <img src="https://img.shields.io/badge/Django-5.2%20LTS-1e4736?logo=django&logoColor=white" alt="Django 5.2 LTS" />
  <img src="https://img.shields.io/badge/Python-3.12-255770?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/API-OpenAPI%203.1%20(Django%20Ninja)-b58a3e" alt="OpenAPI 3.1" />
  <img src="https://img.shields.io/badge/Languages-9%20(RTL%20%2B%20LTR%20%2B%20CJK)-152b22" alt="9 Languages" />
  <img src="https://img.shields.io/badge/License-MIT-4f5e55" alt="MIT License" />
</p>

**English** · [فارسی (Persian README)](README.fa.md)

**Classic Orchard** is a production-ready, multi-tenant agricultural and orchard management SaaS built on **Django 5.2 LTS** and **Django Ninja (OpenAPI 3.1)**. Inspired by the timeless serenity of classical botanical heritage design, it pairs a refined, bi-directional (RTL/LTR) user experience with strict tenant isolation, atomic decimal financial accounting, hyperlocal agro-meteorology, and a mobile-ready REST API.

---

## Key Capabilities

- **Multi-Tenant Architecture & RBAC** — Operate multiple isolated orchard workspaces (`Farm`) with fine-grained role-based permissions (`Owner`, `Operations Manager`, `Agronomist`, `Accountant`, `Field Worker`) enforced across every web view and REST endpoint.
- **IoT & Precision Agriculture Observatory (`/iot/`)** — Provision physical field sensors & smart valves via SHA-256 `X-Device-Key` authentication (HTTPS webhook, MQTT gateway bridge `scripts/mqtt_bridge.py`, LoRaWAN), compute deterministic **FAO-56** $ET_0$/$ET_c$, Tetens canopy VPD, fungal disease pressure, and EC/pH health, and run cooldown + frost-lock (`≤ 1.5 °C`) safety-guarded automation rules.
- **Hybrid Agentic AI Agronomy Copilot (`/copilot/`)** — Multi-step **ReAct** tool-calling agent supporting **Google Gemini**, **OpenAI-Compatible / Local Ollama**, and a zero-key built-in **Neuro-Symbolic Precision Agronomy Engine** (with automatic graceful failover) — strictly governed by **Human-in-the-Loop (HITL)** RBAC approval cards before any valve or field operation executes.
- **Complete Agricultural Domain Model** — Manage land parcels & blocks (`Parcel`), skilled workforce (`Worker`), seasonal operations (`Project`), crop inventory & yield forecasts (`Product`), machinery (`Tools`), proactive alerts (`OrchardAlert`), and an immutable audit chronicle (`ActivityLog`).
- **Precision Financial Ledger & PCI-Safe Cards** — Exact `DecimalField` accounting with `@transaction.atomic` income/expense entries that automatically balance linked bank accounts, PCI-masked card storage (`•••• •••• •••• 7852`), multi-currency support (`IRT`, `IRR`, `USD`, `EUR`), and UTF-8 Excel-friendly CSV exports.
- **Hyperlocal Climate Observatory** — Spatially and language-cached OpenWeatherMap telemetry (with graceful offline fallback), daily Growing Degree Days (`GDD`, base 10 °C), overnight frost risk monitoring, and wind-speed safe spraying advisories (`< 15 km/h`).
- **OpenAPI 3.1 REST API (`/api/v1/*`)** — Built with Django Ninja and Pydantic v2, supporting SHA-256 hashed Bearer tokens (`APIToken`), hardware `X-Device-Key` ingestion/command polling, `X-Farm-ID` tenant switching, and interactive Swagger docs at `/api/docs`.
- **9-Language Internationalization & Heritage SIL OFL Typography** — Full native localization across **9 languages** (`fa`, `en`, `ar`, `de`, `fr`, `nl`, `zh-hans`, `ja`, `ko`) with automatic RTL/LTR layout mirroring, locale-aware numerals/dates, and open-source SIL OFL 1.1 manuscript & classical typography (self-hosted `Amiri` + `Parastoo VF` + `Mikhak VF` for zero-CDN Persian/Arabic, `Cormorant Garamond` + `Source Sans 3` for Latin).
- **Hardened Security & Production Infra** — Duplicate-email-safe authentication backend, SHA-256 single-use expiring password reset tokens, CSRF-protected POST-only logout, WhiteNoise fingerprinted static assets, multi-stage `Dockerfile`, `docker-compose.yml` (PostgreSQL 16 + Redis 7), and GitHub Actions CI.

---

## Screenshots

A visual tour of **Classic Orchard** across Persian RTL, Dark Mode English, Precision IoT Telemetry, Hybrid Agentic AI Copilot, Climate Advisory, Authentication, and Heritage Django Admin:

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/dashboard-fa-rtl.png" alt="Executive Orchard Dashboard (Persian RTL)" /><br />
      <strong>Executive Dashboard — Persian RTL &amp; Financial Ledger</strong><br />
      <sub>Self-hosted Amiri + Parastoo VF · Multi-tenant KPIs &amp; Chart.js analytics</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/dashboard-en-dark.png" alt="Executive Orchard Dashboard (English Dark Mode)" /><br />
      <strong>Executive Dashboard — English LTR (Orchard Night)</strong><br />
      <sub>Cormorant Garamond + Source Sans 3 · Real-time theme &amp; locale mirroring</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/iot-observatory-fa.png" alt="IoT Precision Agriculture Observatory" /><br />
      <strong>IoT &amp; Precision Agriculture Observatory (<code>/iot/</code>)</strong><br />
      <sub>FAO-56 ET0/ETc · Tetens canopy VPD · 7-point moisture curve &amp; valve queue</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/ai-copilot-fa.png" alt="Hybrid Agentic AI Agronomy Copilot" /><br />
      <strong>Agentic AI Agronomy Copilot (<code>/copilot/</code>)</strong><br />
      <sub>Multi-step ReAct tool trace &amp; Human-in-the-Loop (HITL) RBAC approval cards</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/weather-qanat-fa.png" alt="Hyperlocal Climate Qanat Observatory" /><br />
      <strong>Hyperlocal Climate &amp; Frost Observatory (<code>/weather/</code>)</strong><br />
      <sub>Ancient Persian Qanat banner · Daily GDD, frost watch &amp; spraying wind window</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/login-chaharbagh-fa.png" alt="Chaharbagh Heritage Login Portal" /><br />
      <strong>Chaharbagh Heritage Authentication Portal</strong><br />
      <sub>Ancient Persian garden aesthetic · Classical Naskh calligraphy &amp; RBAC access</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>Heritage Django Admin Panel (RTL Fixed Typography)</strong></summary>
<br />
<p align="center">
  <img src="docs/screenshots/admin-heritage-fa.png" alt="Classic Orchard Heritage Django Admin (Persian RTL)" width="90%" /><br />
  <sub>Unified Amiri + Parastoo VF RTL styling with cypress-green accents and zero clipped letter-spacing.</sub>
</p>
</details>

---

## System Architecture

```mermaid
flowchart LR
    Web["Web Browser (9 Languages · RTL/LTR)"] --> Django
    Mobile["Mobile Client (Bearer + X-Farm-ID)"] --> API
    Edge["ESP32 / LoRaWAN / MQTT Bridge (X-Device-Key)"] --> IoTAPI

    subgraph Platform["Classic Orchard — Django 5.2 LTS Modular Monolith"]
        Django["Django Views & BiDi Templates"] --> MW["ActiveFarmMiddleware & RBAC"]
        API["Django Ninja OpenAPI 3.1 (/api/v1/*)"] --> MW
        IoTAPI["IoT Telemetry & Actuator API (/api/v1/iot/*)"] --> IoTSvc["Precision Agronomy (FAO-56 / VPD) & Rules"]
        MW --> Services["Domain, Ledger & Agro-Climate Services"]
        MW --> Agent["Hybrid Agentic AI Copilot (ReAct + HITL)"]
        Agent --> IoTSvc
        Agent --> Services
        Services --> Models["Tenant-Scoped ORM Models"]
        IoTSvc --> Models
    end

    Models --> DB[("PostgreSQL 16 / SQLite")]
    Services --> Cache[("Redis 7 Cache")]
    Services --> Weather["OpenWeatherMap API (Optional)"]
    Agent --> LLM["Gemini / OpenAI / Ollama (Optional)"]
```

See [docs/architecture.md](docs/architecture.md) for the complete ER diagram, tenant isolation invariants, and RBAC permission matrix.

---

## Supported Languages & Open-Source Typography

Every font family in the platform is **100% open-source under the SIL Open Font License 1.1**, pairing classical ancient-Persian / medieval manuscript headings with crisp, uncluttered UI legibility:

| Language | Code | Direction | Open-Source Heritage Typography (SIL OFL 1.1) | Numerals & Calendar |
| :--- | :---: | :---: | :--- | :--- |
| **Persian** *(default)* | `fa` | `RTL` | **Amiri** *(headings)* + **Parastoo VF** *(body, self-hosted WOFF2)* | Persian digits + Jalali date |
| **English** | `en` | `LTR` | **Cormorant Garamond** *(headings)* + **Source Sans 3** *(body)* | Standard Latin + Gregorian |
| **Arabic** | `ar` | `RTL` | **Amiri** *(headings)* + **Mikhak VF** *(body, self-hosted WOFF2)* | Arabic-Indic digits + Arabic locale |
| **German** | `de` | `LTR` | **Cormorant Garamond** + **Source Sans 3** | European `.` thousands / `,` decimals |
| **French** | `fr` | `LTR` | **Cormorant Garamond** + **Source Sans 3** | International grouping + French locale |
| **Dutch** | `nl` | `LTR` | **Cormorant Garamond** + **Source Sans 3** | European `.` thousands / `,` decimals |
| **Simplified Chinese** | `zh-hans` | `LTR` | **ZCOOL XiaoWei** + **Noto Sans SC** | Standard grouping + Chinese locale |
| **Japanese** | `ja` | `LTR` | **Shippori Mincho** + **Zen Maru Gothic** | Standard grouping + Japanese locale |
| **Korean** | `ko` | `LTR` | **Gowun Batang** + **Gowun Dodum** | Standard grouping + Korean locale |

---

## Quick Start

### 1. Local Development (SQLite)

**Prerequisites:**
- **Python 3.12+** (on Windows, download from [python.org](https://www.python.org/downloads/) and check **"Add python.exe to PATH"**).
- **GNU `gettext`** *(optional — compiled 9-language `.mo` catalogs are already bundled in this repository so all 9 languages work immediately out of the box; only install `gettext` if you add or edit `.po` translations)*:
  - **Debian / Ubuntu:** `sudo apt-get install gettext`
  - **macOS:** `brew install gettext && brew link --force gettext`
  - **Windows:** Install the 64-bit static build from [gettext & iconv for Windows](https://mlocati.github.io/articles/gettext-iconv-windows.html) or run `winget install -e --id mlocati.gettext-iconv`.

#### Linux / macOS (Bash / Zsh)

```bash
git clone https://github.com/mjavadzare/agriculture-dashboard.git
cd agriculture-dashboard

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env
python manage.py migrate
# Optional (only if you edit .po translations): python manage.py compilemessages --ignore=.venv
python manage.py createsuperuser
python manage.py runserver
```

#### Windows (PowerShell)

```powershell
git clone https://github.com/mjavadzare/agriculture-dashboard.git
cd agriculture-dashboard

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
# If PowerShell blocks script execution, run once:
# Set-ExecutionPolicy -Scope CurrentUser RemoteSigned

python -m pip install --upgrade pip
pip install -r requirements-dev.txt

Copy-Item .env.example .env
$env:PYTHONUTF8 = "1"
python manage.py migrate
# Optional (only if you edit .po translations): python manage.py compilemessages --ignore=.venv
python manage.py createsuperuser
python manage.py runserver
```

> **Windows Command Prompt (`cmd.exe`) alternative:** Replace `.\.venv\Scripts\Activate.ps1` with `.venv\Scripts\activate.bat`, `Copy-Item .env.example .env` with `copy .env.example .env`, and `$env:PYTHONUTF8 = "1"` with `set PYTHONUTF8=1`.

Once running, open:

- **Web Application:** `http://127.0.0.1:8000/`
- **IoT & Precision Agriculture Observatory:** `http://127.0.0.1:8000/iot/`
- **Agentic AI Agronomy Copilot:** `http://127.0.0.1:8000/copilot/`
- **Interactive OpenAPI Docs (Swagger):** `http://127.0.0.1:8000/api/docs`
- **Django Admin:** `http://127.0.0.1:8000/admin/`

### 2. Docker Compose (PostgreSQL 16 + Redis 7 + Gunicorn — Linux, macOS & Windows)

Docker Desktop on Windows (WSL 2 backend) requires no local Python or `gettext` installation:

```bash
# Linux / macOS
cp .env.example .env
# Windows (PowerShell): Copy-Item .env.example .env

# Edit .env and set a strong SECRET_KEY and ALLOWED_HOSTS
docker compose up --build
```

The container automatically compiles gettext translations at build time, runs database migrations, collects WhiteNoise static assets, and launches Gunicorn on port `8000`.

---

## Running Tests & Quality Checks

```bash
# Run the full automated test suite (security, multi-tenancy, RBAC, ledger, IoT/FAO-56, Agentic AI HITL, 9-language i18n)
pytest -v

# Verify Django system checks and zero unmigrated model drift
python manage.py check
python manage.py makemigrations --check --dry-run
```

---

## Project Structure

```text
agriculture-dashboard/
├── account/                # Hardened auth backend, hashed reset tokens, Bearer APIToken
├── website/                # Multi-tenant models, service layer, CRUD views, Ninja API v1, tests
├── iot/                    # Hardware device provisioning, FAO-56 physics, rules, actuator queue, IoT API
├── agent/                  # Hybrid Gemini/OpenAI/Neuro-Symbolic ReAct Copilot, 7 tools, HITL queue, Agent API
├── scripts/                # Edge MQTT-to-HTTP gateway bridge (mqtt_bridge.py) for ESP32 / LoRaWAN fleets
├── mysite/                 # Core Django 5.2 settings, split dev/prod modules, URL & API router wiring
├── templates/              # BiDi HTML templates (Dashboard, IoT Observatory, AI Copilot, CRUD modals)
├── statics/                # Vanilla CSS design system, JS, artwork, self-hosted Amiri / Parastoo / Mikhak fonts
├── locale/                 # Validated gettext .po catalogs for 8 non-English languages (864 strings each)
├── docs/                   # Architecture, API reference, IoT guide, Agentic AI guide, deployment, i18n
├── .github/workflows/      # Commercial CI pipeline (gettext, checks, migration drift, pytest)
├── Dockerfile              # Multi-stage production container (non-root user)
└── docker-compose.yml      # Full PostgreSQL 16 + Redis 7 + Django stack
```

---

## Documentation

| Document | Description |
| :--- | :--- |
| [docs/architecture.md](docs/architecture.md) | Multi-tenancy design, ER diagram, RBAC matrix, ledger atomicity & agro-climate model |
| [docs/iot.md](docs/iot.md) | IoT hardware provisioning, `X-Device-Key` webhook, MQTT bridge, FAO-56 physics & frost-lock safety |
| [docs/agentic-ai.md](docs/agentic-ai.md) | Hybrid Gemini/OpenAI/Ollama/Neuro-Symbolic ReAct engine, 7 tools & HITL RBAC governance |
| [docs/api.md](docs/api.md) | REST API v1 authentication, `X-Farm-ID` scoping, IoT & AI endpoints, and `curl`/Python examples |
| [docs/deployment.md](docs/deployment.md) | Environment variable reference, Docker/Gunicorn deployment & production security checklist |
| [docs/i18n.md](docs/i18n.md) | 9-language localization workflow, adding new languages, BiDi CSS & SIL OFL font guide |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Development workflow, coding standards, commit conventions & PR checklist |
| [SECURITY.md](SECURITY.md) | Security architecture summary and responsible vulnerability disclosure policy |
| [CHANGELOG.md](CHANGELOG.md) | Versioned release history and commercial milestone changelog |
| [README.fa.md](README.fa.md) | مستندات و راهنمای شروع سریع به زبان فارسی |

---

## License

Released under the [MIT License](LICENSE). Bundled typography is licensed under the **SIL Open Font License 1.1**: [Amiri](statics/fonts/amiri/OFL.txt), [Parastoo](statics/fonts/parastoo/OFL.txt), and [Mikhak](statics/fonts/mikhak/OFL.txt).
