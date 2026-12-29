"""Hybrid Agentic AI reasoning providers: Google Gemini, OpenAI-Compatible/Ollama, and built-in Neuro-Symbolic ReAct."""

from __future__ import annotations

from dataclasses import dataclass
import json
import time
from typing import Any

from decouple import config
from django.utils.translation import get_language, gettext as _
import requests

from agent.models import AgentRun
from agent.tools import AGENT_TOOL_SPECS, OrchardToolExecutor
from website.templatetags.website_tags import fa_number

MAX_TOOL_STEPS = 6


@dataclass
class AgentExecutionOutcome:
    provider: str
    model_name: str
    summary: str
    confidence_score: int
    tool_trace: list[dict[str, Any]]
    latency_ms: int


def detect_configured_provider() -> tuple[str, str]:
    """Select the active reasoning engine based on configured environment keys."""
    preferred = config("AGENT_PROVIDER", default="auto").strip().lower()
    gemini_key = config("GEMINI_API_KEY", default="").strip()
    openai_key = config("OPENAI_API_KEY", default="").strip()
    llm_base = config("LLM_API_BASE", default="").strip()

    if preferred == "gemini" and gemini_key:
        return AgentRun.Provider.GEMINI, config("GEMINI_MODEL", default="gemini-2.5-flash")
    if preferred in {"openai", "openai_compatible", "ollama"} and (openai_key or llm_base):
        return AgentRun.Provider.OPENAI_COMPATIBLE, config("LLM_MODEL", default="gpt-4o-mini")
    if preferred == "neuro_symbolic":
        return AgentRun.Provider.NEURO_SYMBOLIC, "precision-agronomy-v1"

    # Auto mode: use live LLM if credentials exist, otherwise zero-key built-in engine
    if gemini_key:
        return AgentRun.Provider.GEMINI, config("GEMINI_MODEL", default="gemini-2.5-flash")
    if openai_key or llm_base:
        return AgentRun.Provider.OPENAI_COMPATIBLE, config("LLM_MODEL", default="gpt-4o-mini")
    return AgentRun.Provider.NEURO_SYMBOLIC, "precision-agronomy-v1"


def _system_prompt(farm_name: str, active_lang: str, allow_proposals: bool) -> str:
    mode_note = (
        "You may call proposal tools (propose_irrigation_command, propose_field_operation, propose_orchard_alert) "
        "to queue concrete Human-in-the-Loop actions for operator approval whenever real agronomic or operational risks exist."
        if allow_proposals
        else "You are in read-only advisory mode. Do NOT call any propose_* tools."
    )
    return (
        f"You are the Chief Agronomist & Operations AI Copilot for '{farm_name}'. "
        f"Always respond in language code '{active_lang}'. "
        "Before answering, ALWAYS invoke tools to inspect real IoT telemetry, FAO-56 precision agronomy metrics "
        "(ET0, ETc, VPD, soil moisture, disease pressure, frost risk), finances, and operations. "
        "Cite exact numbers from tool observations. Never fabricate telemetry. "
        f"{mode_note}"
    )


def _run_gemini_react(
    *,
    goal: str,
    executor: OrchardToolExecutor,
    model_name: str,
    active_lang: str,
) -> AgentExecutionOutcome:
    api_key = config("GEMINI_API_KEY", default="").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    t0 = time.monotonic()
    trace: list[dict[str, Any]] = []

    contents: list[dict[str, Any]] = [{"role": "user", "parts": [{"text": goal}]}]
    payload_base = {
        "systemInstruction": {"parts": [{"text": _system_prompt(executor.farm.name, active_lang, executor.allow_proposals)}]},
        "tools": [{"functionDeclarations": AGENT_TOOL_SPECS}],
        "generationConfig": {"temperature": 0.25},
    }

    final_text = ""
    for step in range(1, MAX_TOOL_STEPS + 1):
        resp = requests.post(url, json={**payload_base, "contents": contents}, timeout=25)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            break
        parts = candidates[0].get("content", {}).get("parts", [])
        contents.append({"role": "model", "parts": parts})

        fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        text_parts = [p["text"] for p in parts if "text" in p]
        if text_parts:
            final_text = "\n".join(text_parts).strip()

        if not fn_calls:
            break

        response_parts = []
        for call in fn_calls:
            name = call.get("name", "")
            args = call.get("args") or {}
            st = time.monotonic()
            obs = executor.execute(name, args)
            trace.append(
                {
                    "step": len(trace) + 1,
                    "tool": name,
                    "args": args,
                    "observation": _summarize_observation(name, obs),
                    "duration_ms": int((time.monotonic() - st) * 1000),
                }
            )
            response_parts.append({"functionResponse": {"name": name, "response": {"result": obs}}})
        contents.append({"role": "user", "parts": response_parts})

    latency = int((time.monotonic() - t0) * 1000)
    return AgentExecutionOutcome(
        provider=AgentRun.Provider.GEMINI,
        model_name=model_name,
        summary=final_text or str(_("Agronomic inspection completed.")),
        confidence_score=91,
        tool_trace=trace,
        latency_ms=latency,
    )


def _run_openai_compatible_react(
    *,
    goal: str,
    executor: OrchardToolExecutor,
    model_name: str,
    active_lang: str,
) -> AgentExecutionOutcome:
    api_key = config("OPENAI_API_KEY", default="ollama").strip() or "ollama"
    base_url = config("LLM_API_BASE", default="https://api.openai.com/v1").rstrip("/")
    url = f"{base_url}/chat/completions"
    t0 = time.monotonic()
    trace: list[dict[str, Any]] = []

    tools_schema = [
        {"type": "function", "function": {"name": s["name"], "description": s["description"], "parameters": s["parameters"]}}
        for s in AGENT_TOOL_SPECS
    ]
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": _system_prompt(executor.farm.name, active_lang, executor.allow_proposals)},
        {"role": "user", "content": goal},
    ]

    final_text = ""
    for _step in range(1, MAX_TOOL_STEPS + 1):
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model_name, "messages": messages, "tools": tools_schema, "temperature": 0.25},
            timeout=25,
        )
        resp.raise_for_status()
        msg = resp.json()["choices"][0]["message"]
        messages.append(msg)
        if msg.get("content"):
            final_text = msg["content"].strip()

        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            break

        for tc in tool_calls:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            raw_args = fn.get("arguments", "{}")
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
            st = time.monotonic()
            obs = executor.execute(name, args)
            trace.append(
                {
                    "step": len(trace) + 1,
                    "tool": name,
                    "args": args,
                    "observation": _summarize_observation(name, obs),
                    "duration_ms": int((time.monotonic() - st) * 1000),
                }
            )
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", name),
                    "content": json.dumps(obs, ensure_ascii=False),
                }
            )

    latency = int((time.monotonic() - t0) * 1000)
    return AgentExecutionOutcome(
        provider=AgentRun.Provider.OPENAI_COMPATIBLE,
        model_name=model_name,
        summary=final_text or str(_("Agronomic inspection completed.")),
        confidence_score=90,
        tool_trace=trace,
        latency_ms=latency,
    )


def _summarize_observation(tool_name: str, obs: dict) -> str:
    if "error" in obs:
        return f"Error: {obs['error']}"
    if tool_name == "get_farm_telemetry_and_devices":
        return str(_("Found %(count)s active IoT devices.") % {"count": obs.get("device_count", 0)})
    if tool_name == "compute_precision_agronomy":
        return str(
            _("ET0=%(et0)s mm/day, VPD=%(vpd)s kPa, Peak Disease=%(dis)s/100, Frost=%(frost)s")
            % {
                "et0": fa_number(obs.get("et0_mm_day", 0)),
                "vpd": fa_number(obs.get("avg_vpd_kpa", 0)),
                "dis": fa_number(obs.get("peak_disease_score", 0)),
                "frost": obs.get("frost_status", ""),
            }
        )
    if tool_name == "get_orchard_financial_health":
        return str(
            _("Monthly Expense=%(exp)s, Net Balance=%(bal)s %(cur)s")
            % {
                "exp": fa_number(obs.get("monthly_expense", 0)),
                "bal": fa_number(obs.get("net_balance", 0)),
                "cur": obs.get("currency", ""),
            }
        )
    if tool_name == "get_operations_and_workforce":
        return str(
            _("%(ops)s open operations, %(workers)s workers ready.")
            % {"ops": fa_number(obs.get("open_operations_count", 0)), "workers": fa_number(obs.get("available_workers_count", 0))}
        )
    if "proposal_id" in obs:
        return str(_("Queued HITL Proposal #%(id)s (pending human approval).") % {"id": obs["proposal_id"]})
    return json.dumps(obs, ensure_ascii=False)[:180]


def _run_neuro_symbolic_react(*, goal: str, executor: OrchardToolExecutor) -> AgentExecutionOutcome:
    """Built-in deterministic multi-step ReAct agent executing real tools with localized synthesis."""
    t0 = time.monotonic()
    trace: list[dict[str, Any]] = []

    def call_tool(name: str, args: dict | None = None) -> dict:
        st = time.monotonic()
        obs = executor.execute(name, args or {})
        trace.append(
            {
                "step": len(trace) + 1,
                "tool": name,
                "args": args or {},
                "observation": _summarize_observation(name, obs),
                "duration_ms": int((time.monotonic() - st) * 1000),
            }
        )
        return obs

    # 1. Perception Phase — Execute all 4 real read tools
    telemetry = call_tool("get_farm_telemetry_and_devices")
    agronomy = call_tool("compute_precision_agronomy")
    finances = call_tool("get_orchard_financial_health")
    ops = call_tool("get_operations_and_workforce")

    actuators = [d for d in telemetry.get("devices", []) if d.get("is_actuator")]
    low_batt_devices = [d for d in telemetry.get("devices", []) if d.get("battery_pct") is not None and d["battery_pct"] < 25]

    findings: list[str] = []
    proposals_created = 0

    # 2. Reasoning & Action Proposal Phase (Human-in-the-Loop)
    findings.append(
        str(
            _("Precision Climate & Water Balance: Reference ET0 is %(et0)s mm/day, average canopy VPD is %(vpd)s kPa, daily GDD is %(gdd)s, and frost status is %(frost)s.")
            % {
                "et0": fa_number(agronomy["et0_mm_day"]),
                "vpd": fa_number(agronomy["avg_vpd_kpa"]),
                "gdd": fa_number(agronomy["daily_gdd"]),
                "frost": agronomy["frost_status"],
            }
        )
    )

    for p in agronomy.get("parcels", []):
        irr = p["irrigation"]
        dis = p["disease"]
        chem = p["chemistry"]

        # Moisture stress -> Propose valve actuation or irrigation operation
        if irr["urgency"] in {"critical", "high"}:
            findings.append(
                str(
                    _("Water Stress Detected on '%(parcel)s': Soil moisture is %(moist)s%% (deficit %(def)s%%). Recommended net irrigation: %(liters)s L (~%(mins)s min).")
                    % {
                        "parcel": p["parcel_name"],
                        "moist": fa_number(p["soil_moisture_pct"]),
                        "def": fa_number(irr["moisture_deficit_pct"]),
                        "liters": fa_number(irr["recommended_liters"]),
                        "mins": fa_number(max(15, irr["recommended_minutes"])),
                    }
                )
            )
            if executor.allow_proposals:
                if actuators:
                    target_valve = next((a for a in actuators if a.get("parcel_id") == p["parcel_id"]), actuators[0])
                    call_tool(
                        "propose_irrigation_command",
                        {
                            "device_id": target_valve["id"],
                            "command_type": "open_valve",
                            "duration_minutes": max(15, irr["recommended_minutes"] or 25),
                            "title": str(
                                _("Open Drip Valve — %(parcel)s (%(mins)s min)")
                                % {"parcel": p["parcel_name"], "mins": max(15, irr["recommended_minutes"] or 25)}
                            ),
                            "rationale": str(
                                _("Soil moisture dropped to %(moist)s%% with ET0 %(et0)s mm/day and VPD %(vpd)s kPa. Opening '%(valve)s' replenishes root-zone deficit safely.")
                                % {
                                    "moist": fa_number(p["soil_moisture_pct"]),
                                    "et0": fa_number(agronomy["et0_mm_day"]),
                                    "vpd": fa_number(p["vpd_kpa"]),
                                    "valve": target_valve["name"],
                                }
                            ),
                            "risk_level": "medium" if irr["urgency"] == "critical" else "low",
                        },
                    )
                    proposals_created += 1
                else:
                    call_tool(
                        "propose_field_operation",
                        {
                            "title": str(_("Schedule Irrigation — %(parcel)s") % {"parcel": p["parcel_name"]}),
                            "operation_name": str(_("Precision Irrigation — %(parcel)s") % {"parcel": p["parcel_name"]}),
                            "category": "irrigation",
                            "parcel_id": p["parcel_id"],
                            "estimated_hours": 3,
                            "estimated_budget": 0,
                            "rationale": str(
                                _("Soil moisture on '%(parcel)s' is %(moist)s%%. No automated valve is linked; schedule manual irrigation crew.")
                                % {"parcel": p["parcel_name"], "moist": fa_number(p["soil_moisture_pct"])}
                            ),
                            "risk_level": "low",
                        },
                    )
                    proposals_created += 1

        # Fungal disease pressure -> Propose preventive spraying (checking wind safety!)
        if dis["score"] >= 55:
            wind_ok = float(agronomy.get("wind_kmh", 0)) <= 15.0
            findings.append(
                str(
                    _("Fungal Pressure on '%(parcel)s': Risk index %(score)s/100 (leaf wetness %(lw)s%%, RH %(rh)s%%).")
                    % {
                        "parcel": p["parcel_name"],
                        "score": fa_number(dis["score"]),
                        "lw": fa_number(p["leaf_wetness_pct"] or 0),
                        "rh": fa_number(p["air_humidity_pct"]),
                    }
                )
            )
            if executor.allow_proposals:
                call_tool(
                    "propose_field_operation",
                    {
                        "title": str(_("Preventive Fungicide Window — %(parcel)s") % {"parcel": p["parcel_name"]}),
                        "operation_name": str(_("Canopy Protection Spray — %(parcel)s") % {"parcel": p["parcel_name"]}),
                        "category": "spraying",
                        "parcel_id": p["parcel_id"],
                        "estimated_hours": 4,
                        "estimated_budget": 1500000 if executor.farm.currency == "IRT" else 120,
                        "rationale": str(
                            _("Fungal risk reached %(score)s/100. Current wind is %(wind)s km/h (%(status)s).")
                            % {
                                "score": fa_number(dis["score"]),
                                "wind": fa_number(agronomy["wind_kmh"]),
                                "status": _("safe spray window") if wind_ok else _("wait for calm morning wind"),
                            }
                        ),
                        "risk_level": "medium",
                    },
                )
                proposals_created += 1

        # Soil salinity / pH warning
        if not chem["healthy"]:
            findings.append(
                str(
                    _("Root-Zone Chemistry Attention on '%(parcel)s': EC=%(ec)s dS/m, pH=%(ph)s.")
                    % {
                        "parcel": p["parcel_name"],
                        "ec": fa_number(p["soil_ec_ds_m"] or 0),
                        "ph": fa_number(p["soil_ph"] or 7),
                    }
                )
            )

    # Low battery sensor alert
    if low_batt_devices and executor.allow_proposals:
        names = ", ".join(d["name"] for d in low_batt_devices[:3])
        call_tool(
            "propose_orchard_alert",
            {
                "title": str(_("Low IoT Sensor Battery Warning")),
                "message": str(_("Replace or recharge battery soon on: %(names)s.") % {"names": names}),
                "severity": "warning",
                "rationale": str(_("Prevent telemetry gaps during critical irrigation windows.")),
            },
        )
        proposals_created += 1

    # Financial & Operations synthesis
    budget_note = ""
    if finances.get("budget_utilization_pct") is not None:
        budget_note = str(
            _(" Monthly budget utilization is %(pct)s%%.") % {"pct": fa_number(finances["budget_utilization_pct"])}
        )
    findings.append(
        str(
            _("Operations & Finances: %(ops)s open operations with %(workers)s available workers; net ledger balance is %(bal)s %(cur)s.%(budget)s")
            % {
                "ops": fa_number(ops["open_operations_count"]),
                "workers": fa_number(ops["available_workers_count"]),
                "bal": fa_number(finances["net_balance"]),
                "cur": executor.farm.currency_label,
                "budget": budget_note,
            }
        )
    )

    if proposals_created == 0 and executor.allow_proposals and telemetry["device_count"] == 0:
        call_tool(
            "propose_orchard_alert",
            {
                "title": str(_("Connect Field IoT Sensors for Automated Precision Irrigation")),
                "message": str(
                    _("Provision a soil moisture probe or run the Digital Twin Simulator in the IoT Observatory to unlock real-time moisture-driven valve proposals.")
                ),
                "severity": "info",
                "rationale": str(_("No active IoT sensors were detected in this workspace yet.")),
            },
        )
        proposals_created += 1

    confidence = 92 if telemetry["device_count"] > 0 else 78
    latency = int((time.monotonic() - t0) * 1000)
    return AgentExecutionOutcome(
        provider=AgentRun.Provider.NEURO_SYMBOLIC,
        model_name="precision-agronomy-v1",
        summary="\n\n".join(findings),
        confidence_score=confidence,
        tool_trace=trace,
        latency_ms=latency,
    )


def execute_agent_reasoning(*, goal: str, executor: OrchardToolExecutor) -> AgentExecutionOutcome:
    """Dispatch to configured live LLM provider with automatic graceful fallback to Neuro-Symbolic engine."""
    provider, model_name = detect_configured_provider()
    active_lang = (get_language() or "en").lower()

    if provider == AgentRun.Provider.GEMINI:
        try:
            return _run_gemini_react(goal=goal, executor=executor, model_name=model_name, active_lang=active_lang)
        except Exception:
            return _run_neuro_symbolic_react(goal=goal, executor=executor)

    if provider == AgentRun.Provider.OPENAI_COMPATIBLE:
        try:
            return _run_openai_compatible_react(goal=goal, executor=executor, model_name=model_name, active_lang=active_lang)
        except Exception:
            return _run_neuro_symbolic_react(goal=goal, executor=executor)

    return _run_neuro_symbolic_react(goal=goal, executor=executor)
