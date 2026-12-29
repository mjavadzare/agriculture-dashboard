# Agentic AI Agronomy Copilot Guide

Classic Orchard integrates a **Hybrid Agentic AI Agronomy Copilot** (`agent` app, `/copilot/`, and `/api/v1/agent/*`) built on a transparent **ReAct (Reason + Act)** tool-calling loop with strict **Human-in-the-Loop (HITL)** execution governance and RBAC enforcement.

---

## 1. Hybrid Tri-Engine Architecture

The copilot supports cloud LLMs, self-hosted private models, and offline deterministic execution through a single unified interface (`agent/providers.py`):

| Priority / Mode | Provider (`AGENT_PROVIDER`) | Configuration Env Vars | Best For |
| :--- | :--- | :--- | :--- |
| **1. Google Gemini** | `gemini` (or `auto` with key) | `GEMINI_API_KEY`, `GEMINI_MODEL` *(default `gemini-2.5-flash`)* | Production cloud reasoning with native REST `functionDeclarations` tool calling |
| **2. OpenAI-Compatible / Ollama** | `openai` (or `auto` with key/base) | `OPENAI_API_KEY`, `LLM_API_BASE`, `LLM_MODEL` *(default `gpt-4o-mini`)* | OpenAI, vLLM, Groq, Together, or on-premise private **Ollama** deployments |
| **3. Built-in Precision Agronomy Engine** | `neuro_symbolic` *(zero-key default)* | None required | Air-gapped orchards, local demos, deterministic CI testing, and automatic failover |

> **Graceful Fallback Invariant:** Whenever a live `gemini` or `openai` provider call times out, hits rate limits, or encounters network errors, the orchestrator automatically falls back to the built-in **Neuro-Symbolic Precision Agronomy Engine** so operators never face a broken workflow.

---

## 2. ReAct Execution Flow & Safety Boundaries

```mermaid
flowchart TD
    User["Operator Mission / Quick Patrol (/copilot/ or POST /api/v1/agent/runs)"] --> Engine["Hybrid Reasoning Engine\n(Gemini · OpenAI/Ollama · Neuro-Symbolic)"]
    Engine -->|Tool Call 1..N| Exec["OrchardToolExecutor (Tenant-Scoped)"]
    Exec --> ReadTools["Perception Tools (Read-Only)\nIoT · FAO-56 · Finances · Operations"]
    Exec --> PropTools["Proposal Tools (HITL Only)\nIrrigation · Field Task · Alert"]
    ReadTools -->|Structured JSON Observation| Engine
    PropTools -->|Creates Pending AgentActionProposal| Queue[("HITL Approval Queue")]
    Engine --> Audit["Persisted AgentRun\n(Executive Synthesis + Full Tool Trace)"]
    Queue -->|Authorized Owner/Manager/Agronomist| Review{"Human Review"}
    Review -->|Approve & Execute| Atomic["@transaction.atomic Execution\n(ActuatorCommand / Project / OrchardAlert)"]
    Review -->|Reject| Rejected["Marked Rejected + Audited"]
```

### Core Safety Invariants

1. **Zero Autonomous Physical Actuation**: Neither an LLM nor the neuro-symbolic engine can ever directly open an irrigation valve, dispatch a pump, or create field operations during an inspection run. Every mutating tool strictly creates a `PENDING` `AgentActionProposal`.
2. **Read-Only Audit Mode (`audit_only`)**: When launched in `Read-Only Agronomic Audit` mode, proposal tools are blocked inside `OrchardToolExecutor`, guaranteeing zero side effects even at the proposal layer.
3. **RBAC + Cross-Tenant Execution Gate**: Approving or rejecting a proposal via web UI or REST API enforces `farm_membership.can_manage_operations` (`Owner`, `Operations Manager`, or `Agronomist`) and verifies `proposal.farm_id == active_farm.id`. Unauthorized roles (`Accountant`, `Field Worker`) or cross-tenant tokens deterministically receive `403` / `404`.
4. **Full Auditability**: Every `AgentRun` persists its `goal`, `provider`, `model_name`, `confidence_score`, `latency_ms`, `summary`, and ordered `tool_trace` JSON, and records an immutable entry in `ActivityLog`.

---

## 3. Tenant-Scoped ReAct Tool Catalog (`agent/tools.py`)

All 7 tools share a unified JSON Schema (`AGENT_TOOL_SPECS`) consumed identically by Gemini, OpenAI/Ollama, and the built-in Neuro-Symbolic engine:

| Tool Name | Category | Description |
| :--- | :--- | :--- |
| `get_farm_telemetry_and_devices` | Perception (Read) | Lists active IoT devices, battery levels, RSSI signal, and latest root-zone/canopy readings. |
| `compute_precision_agronomy` | Perception (Read) | Computes farm-wide FAO-56 $ET_0$, canopy VPD, per-parcel $ET_c$, recommended irrigation liters/minutes, fungal disease score, and EC/pH health. |
| `get_orchard_financial_health` | Perception (Read) | Returns monthly expense, annual income, net ledger balance, monthly budget utilization (`%`), and currency. |
| `get_operations_and_workforce` | Perception (Read) | Returns active field operations (`completion < 100%`), assigned personnel, and available workforce capacity. |
| `propose_irrigation_command` | Proposal (HITL) | Queues an `actuator_command` proposal targeting an active valve/pump (duration safely clamped to `5–120 min`). |
| `propose_field_operation` | Proposal (HITL) | Queues a `schedule_operation` proposal (e.g., preventive canopy spray, manual irrigation crew) for human sign-off. |
| `propose_orchard_alert` | Proposal (HITL) | Queues a `create_alert` proposal (e.g., low sensor battery, EC salinity warning) for operator publication. |

---

## 4. Configuring Live LLM Providers

Update `.env` (see `.env.example`) and restart the application server:

### Option A — Google Gemini

```dotenv
AGENT_PROVIDER=gemini
GEMINI_API_KEY=your-google-ai-studio-key
GEMINI_MODEL=gemini-2.5-flash
```

### Option B — OpenAI or Local Ollama

```dotenv
# OpenAI Cloud
AGENT_PROVIDER=openai
OPENAI_API_KEY=sk-...
LLM_API_BASE=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini

# Or Private Local Ollama (no external cloud required)
# AGENT_PROVIDER=openai
# OPENAI_API_KEY=ollama
# LLM_API_BASE=http://127.0.0.1:11434/v1
# LLM_MODEL=qwen2.5:14b
```

### Option C — Built-in Deterministic Engine (Default)

```dotenv
AGENT_PROVIDER=neuro_symbolic
```

---

## 5. REST API Quick Example

```bash
export API_TOKEN="orch_your_token_here"
export BASE_URL="http://127.0.0.1:8000"

# 1. Check active reasoning engine and pending proposal count
curl -sS "$BASE_URL/api/v1/agent/status" \
  -H "Authorization: Bearer $API_TOKEN" | jq

# 2. Launch a multi-step ReAct orchard inspection
curl -sS -X POST "$BASE_URL/api/v1/agent/runs" \
  -H "Authorization: Bearer $API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "goal": "Inspect soil moisture, VPD, disease pressure, and propose safe irrigation",
    "mode": "copilot"
  }' | jq

# 3. Approve & execute a queued HITL proposal (requires Owner / Manager / Agronomist role)
curl -sS -X POST "$BASE_URL/api/v1/agent/proposals/1/approve" \
  -H "Authorization: Bearer $API_TOKEN" | jq
```

For full schema definitions across all endpoints, see [docs/api.md](api.md) or browse the live OpenAPI 3.1 console at `/api/docs`.
