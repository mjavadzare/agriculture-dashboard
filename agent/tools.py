"""Tenant-scoped executable tools for the Agentic AI Agronomy Copilot.

Every tool strictly binds to `(farm, run)` and never executes physical actuator
or operational mutations directly — mutations are emitted as Human-in-the-Loop
`AgentActionProposal` records that require explicit RBAC-checked operator approval.
"""

from __future__ import annotations

from typing import Any

from agent.models import AgentActionProposal, AgentRun
from iot.models import ActuatorCommand, IoTDevice
from iot.services import compute_farm_precision_analytics
from website.models import Card, Farm, Project, Worker
from website.services import compute_dashboard_analytics, fetch_farm_weather

AGENT_TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_farm_telemetry_and_devices",
        "description": "Retrieve active IoT devices, battery/signal health, and latest sensor telemetry for the active farm.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "compute_precision_agronomy",
        "description": "Compute FAO-56 ET0/ETc crop water demand, VPD, soil moisture stress, fungal disease pressure, and frost risk per parcel.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_orchard_financial_health",
        "description": "Inspect live monthly expenses, annual revenue, net balance, budget cap headroom, and bank account balances.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_operations_and_workforce",
        "description": "List incomplete orchard operations/projects and currently available skilled field workers.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "propose_irrigation_command",
        "description": "Propose a Human-in-the-Loop IoT irrigation/cooling valve command awaiting farmer approval.",
        "parameters": {
            "type": "object",
            "properties": {
                "device_id": {"type": "integer", "description": "ID of an active irrigation valve IoTDevice in this farm."},
                "command_type": {
                    "type": "string",
                    "enum": ["open_valve", "close_valve", "start_pump", "stop_pump", "mist_cooling"],
                },
                "duration_minutes": {"type": "integer", "description": "Safe duration in minutes (1–120)."},
                "title": {"type": "string", "description": "Short human-readable action title."},
                "rationale": {"type": "string", "description": "Agronomic reasoning citing sensor and ET0/VPD metrics."},
                "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
            },
            "required": ["command_type", "duration_minutes", "title", "rationale"],
        },
    },
    {
        "name": "propose_field_operation",
        "description": "Propose scheduling a concrete orchard field operation (spraying, pruning, irrigation, fertilizing, maintenance) awaiting farmer approval.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Action proposal title."},
                "operation_name": {"type": "string", "description": "Name of the Project to schedule."},
                "category": {
                    "type": "string",
                    "enum": ["irrigation", "spraying", "pruning", "harvest", "fertilizing", "maintenance", "other"],
                },
                "parcel_id": {"type": "integer", "description": "Optional target parcel ID."},
                "estimated_hours": {"type": "number", "description": "Estimated work hours."},
                "estimated_budget": {"type": "number", "description": "Estimated cost in farm currency."},
                "rationale": {"type": "string", "description": "Why this field operation is recommended now."},
                "risk_level": {"type": "string", "enum": ["low", "medium", "high"]},
            },
            "required": ["title", "operation_name", "category", "rationale"],
        },
    },
    {
        "name": "propose_orchard_alert",
        "description": "Propose publishing a prioritized agronomic or financial alert awaiting farmer approval.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "message": {"type": "string"},
                "severity": {"type": "string", "enum": ["info", "warning", "danger"]},
                "rationale": {"type": "string"},
            },
            "required": ["title", "message", "severity", "rationale"],
        },
    },
]


class OrchardToolExecutor:
    """Strictly tenant-scoped executor for all Agentic AI tools."""

    def __init__(self, *, farm: Farm, run: AgentRun, allow_proposals: bool = True):
        self.farm = farm
        self.run = run
        self.allow_proposals = allow_proposals

    def execute(self, tool_name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        args = args or {}
        handler = getattr(self, f"_tool_{tool_name}", None)
        if handler is None:
            return {"error": f"Unknown tool: {tool_name}"}
        return handler(args)

    def _tool_get_farm_telemetry_and_devices(self, _args: dict) -> dict:
        devices = list(IoTDevice.objects.filter(farm=self.farm, is_active=True).select_related("parcel"))
        return {
            "farm_name": self.farm.name,
            "device_count": len(devices),
            "devices": [
                {
                    "id": d.id,
                    "name": d.name,
                    "device_eui": d.device_eui,
                    "device_type": d.device_type,
                    "is_actuator": d.is_actuator,
                    "parcel_id": d.parcel_id,
                    "parcel_name": d.parcel.name if d.parcel else None,
                    "status": d.status,
                    "battery_pct": d.battery_pct,
                    "signal_rssi": d.signal_rssi,
                }
                for d in devices
            ],
        }

    def _tool_compute_precision_agronomy(self, _args: dict) -> dict:
        iot_analytics = compute_farm_precision_analytics(self.farm)
        weather = fetch_farm_weather(self.farm)
        return {
            "et0_mm_day": iot_analytics["et0_mm"],
            "avg_soil_moisture_pct": iot_analytics["avg_soil_moisture"],
            "avg_vpd_kpa": iot_analytics["avg_vpd_kpa"],
            "peak_disease_score": iot_analytics["peak_disease_score"],
            "wind_kmh": weather["wind_kmh"],
            "daily_gdd": weather["daily_gdd"],
            "frost_status": weather["frost_status"],
            "spraying_advisory": weather["spraying_advisory"],
            "parcels": iot_analytics["parcel_snapshots"],
        }

    def _tool_get_orchard_financial_health(self, _args: dict) -> dict:
        dash = compute_dashboard_analytics(self.farm)
        cards = list(Card.objects.filter(farm=self.farm))
        total_cash = sum(float(c.budget) for c in cards)
        budget_cap = float(self.farm.monthly_budget_target)
        monthly_exp = float(dash["monthly_expense"])
        utilization_pct = round((monthly_exp / budget_cap) * 100.0, 1) if budget_cap > 0 else None
        return {
            "currency": self.farm.currency,
            "monthly_expense": monthly_exp,
            "monthly_budget_cap": budget_cap,
            "budget_utilization_pct": utilization_pct,
            "annual_income": float(dash["annual_income"]),
            "net_balance": float(dash["net_balance"]),
            "total_card_balance": total_cash,
        }

    def _tool_get_operations_and_workforce(self, _args: dict) -> dict:
        open_projects = list(Project.objects.filter(farm=self.farm, completion__lt=100).select_related("parcel")[:15])
        workers = list(Worker.objects.filter(farm=self.farm, status=True)[:20])
        return {
            "open_operations_count": len(open_projects),
            "open_operations": [
                {
                    "id": p.id,
                    "name": p.name,
                    "category": p.category,
                    "parcel": p.parcel.name if p.parcel else None,
                    "completion": p.completion,
                    "budget": float(p.budget),
                }
                for p in open_projects
            ],
            "available_workers_count": len(workers),
            "available_workers": [{"id": w.id, "name": w.name, "skill": w.skill} for w in workers],
        }

    def _tool_propose_irrigation_command(self, args: dict) -> dict:
        if not self.allow_proposals:
            return {"skipped": True, "reason": "Read-only advisor mode does not create proposals."}
        device_id = args.get("device_id")
        device = None
        if device_id:
            device = IoTDevice.objects.filter(pk=device_id, farm=self.farm, is_active=True).first()
        if device is None:
            device = IoTDevice.objects.filter(
                farm=self.farm,
                device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
                is_active=True,
            ).first()
        if device is None:
            return {"error": "No active irrigation valve device registered in this farm."}

        cmd_type = args.get("command_type", ActuatorCommand.CommandType.OPEN_VALVE)
        valid_cmds = set(ActuatorCommand.CommandType.values)
        if cmd_type not in valid_cmds:
            cmd_type = ActuatorCommand.CommandType.OPEN_VALVE
        safe_duration = max(1, min(120, int(args.get("duration_minutes", 25))))

        proposal = AgentActionProposal.objects.create(
            farm=self.farm,
            run=self.run,
            action_type=AgentActionProposal.ActionType.ACTUATOR_COMMAND,
            title=str(args.get("title", f"{cmd_type} ({safe_duration} min)"))[:180],
            rationale=str(args.get("rationale", "")),
            risk_level=args.get("risk_level", AgentActionProposal.RiskLevel.MEDIUM),
            payload={
                "device_id": device.id,
                "device_name": device.name,
                "command_type": cmd_type,
                "duration_minutes": safe_duration,
            },
        )
        return {"proposal_id": proposal.id, "status": proposal.status, "device": device.name}

    def _tool_propose_field_operation(self, args: dict) -> dict:
        if not self.allow_proposals:
            return {"skipped": True, "reason": "Read-only advisor mode does not create proposals."}
        category = args.get("category", Project.Category.OTHER)
        if category not in set(Project.Category.values):
            category = Project.Category.OTHER
        parcel_id = args.get("parcel_id")
        if parcel_id and not self.farm.parcels.filter(pk=parcel_id).exists():
            parcel_id = None

        proposal = AgentActionProposal.objects.create(
            farm=self.farm,
            run=self.run,
            action_type=AgentActionProposal.ActionType.SCHEDULE_OPERATION,
            title=str(args.get("title", args.get("operation_name", "Field Operation")))[:180],
            rationale=str(args.get("rationale", "")),
            risk_level=args.get("risk_level", AgentActionProposal.RiskLevel.LOW),
            payload={
                "operation_name": str(args.get("operation_name", "Orchard Task"))[:180],
                "category": category,
                "parcel_id": parcel_id,
                "estimated_hours": float(args.get("estimated_hours", 4)),
                "estimated_budget": float(args.get("estimated_budget", 0)),
            },
        )
        return {"proposal_id": proposal.id, "status": proposal.status}

    def _tool_propose_orchard_alert(self, args: dict) -> dict:
        if not self.allow_proposals:
            return {"skipped": True, "reason": "Read-only advisor mode does not create proposals."}
        severity = args.get("severity", "warning")
        if severity not in {"info", "success", "warning", "danger"}:
            severity = "warning"
        proposal = AgentActionProposal.objects.create(
            farm=self.farm,
            run=self.run,
            action_type=AgentActionProposal.ActionType.CREATE_ALERT,
            title=str(args.get("title", "Agronomic Alert"))[:180],
            rationale=str(args.get("rationale", args.get("message", ""))),
            risk_level=AgentActionProposal.RiskLevel.LOW,
            payload={
                "alert_title": str(args.get("title", "Agronomic Alert"))[:160],
                "message": str(args.get("message", "")),
                "severity": severity,
            },
        )
        return {"proposal_id": proposal.id, "status": proposal.status}
