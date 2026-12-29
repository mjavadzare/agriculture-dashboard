"""Orchestration and Human-in-the-Loop (HITL) execution services for the Agentic AI Copilot."""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from agent.models import AgentActionProposal, AgentRun
from agent.providers import execute_agent_reasoning
from agent.tools import OrchardToolExecutor
from iot.models import ActuatorCommand, IoTDevice
from iot.services import dispatch_actuator_command
from website.models import Farm, FarmMembership, OrchardAlert, Parcel, Project
from website.services import record_activity


def run_orchard_agent(
    *,
    farm: Farm,
    goal: str,
    actor=None,
    mode: str = AgentRun.Mode.COPILOT,
) -> AgentRun:
    """Execute a full tenant-scoped Perception -> Reasoning -> Proposal AgentRun."""
    clean_goal = (goal or "").strip() or str(_("Run full precision agronomy, irrigation, and financial health inspection"))
    allow_proposals = mode != AgentRun.Mode.ADVISOR

    run = AgentRun.objects.create(
        farm=farm,
        initiated_by=actor if getattr(actor, "is_authenticated", False) else None,
        goal=clean_goal[:300],
        mode=mode,
        status=AgentRun.Status.RUNNING,
    )

    executor = OrchardToolExecutor(farm=farm, run=run, allow_proposals=allow_proposals)
    try:
        outcome = execute_agent_reasoning(goal=clean_goal, executor=executor)
        run.provider = outcome.provider
        run.model_name = outcome.model_name
        run.summary = outcome.summary
        run.confidence_score = outcome.confidence_score
        run.tool_trace = outcome.tool_trace
        run.latency_ms = outcome.latency_ms
        run.status = AgentRun.Status.COMPLETED
        run.save()
        record_activity(
            farm,
            actor,
            "ai",
            _("AI Agronomy Agent completed inspection (%(steps)s tool calls).") % {"steps": len(outcome.tool_trace)},
        )
    except Exception as exc:
        run.status = AgentRun.Status.FAILED
        run.summary = str(exc)
        run.save(update_fields=["status", "summary"])
    return run


@transaction.atomic
def approve_and_execute_proposal(
    *,
    proposal: AgentActionProposal,
    actor,
    membership: FarmMembership,
) -> tuple[bool, str]:
    """Strictly verify RBAC and atomically execute an AI-proposed orchard action."""
    if proposal.farm_id != membership.farm_id:
        raise PermissionError("Cross-tenant proposal approval forbidden.")
    if proposal.status != AgentActionProposal.Status.PENDING:
        return False, str(_("This proposal has already been reviewed."))

    if proposal.action_type in {
        AgentActionProposal.ActionType.ACTUATOR_COMMAND,
        AgentActionProposal.ActionType.SCHEDULE_OPERATION,
    }:
        if not membership.can_manage_operations:
            raise PermissionError("Insufficient RBAC role to approve operational or actuator actions.")
    elif not (membership.can_manage_operations or membership.can_manage_farm):
        raise PermissionError("Insufficient RBAC role to approve alerts.")

    payload = proposal.payload or {}
    result_msg = ""

    if proposal.action_type == AgentActionProposal.ActionType.ACTUATOR_COMMAND:
        device = IoTDevice.objects.filter(
            pk=payload.get("device_id"),
            farm=proposal.farm,
            is_active=True,
        ).first()
        if device is None:
            return False, str(_("Target IoT valve/pump device was not found in this orchard."))
        cmd = dispatch_actuator_command(
            farm=proposal.farm,
            device=device,
            command_type=payload.get("command_type", ActuatorCommand.CommandType.OPEN_VALVE),
            duration_minutes=int(payload.get("duration_minutes", 25)),
            source=ActuatorCommand.Source.AGENT_APPROVED,
            actor=actor,
            notes=proposal.title,
        )
        result_msg = str(
            _("Actuator command #%(id)s queued on '%(device)s' for %(mins)s min.")
            % {"id": cmd.id, "device": device.name, "mins": cmd.duration_minutes}
        )

    elif proposal.action_type == AgentActionProposal.ActionType.SCHEDULE_OPERATION:
        parcel = None
        if payload.get("parcel_id"):
            parcel = Parcel.objects.filter(pk=payload["parcel_id"], farm=proposal.farm).first()
        project = Project.objects.create(
            farm=proposal.farm,
            parcel=parcel,
            name=str(payload.get("operation_name") or proposal.title)[:180],
            category=payload.get("category", Project.Category.OTHER),
            work_hours=Decimal(str(payload.get("estimated_hours", 4))),
            budget=Decimal(str(payload.get("estimated_budget", 0))),
            completion=0,
        )
        record_activity(
            proposal.farm,
            actor,
            "project",
            _("Approved AI-proposed operation '%(name)s'.") % {"name": project.name},
        )
        result_msg = str(_("Scheduled operation '%(name)s' (#%(id)s).") % {"name": project.name, "id": project.id})

    elif proposal.action_type == AgentActionProposal.ActionType.CREATE_ALERT:
        alert = OrchardAlert.objects.create(
            farm=proposal.farm,
            title=str(payload.get("alert_title") or proposal.title)[:160],
            message=str(payload.get("message") or proposal.rationale),
            severity=payload.get("severity", OrchardAlert.Severity.WARNING),
            category="ai",
        )
        result_msg = str(_("Published orchard alert #%(id)s.") % {"id": alert.id})

    proposal.status = AgentActionProposal.Status.EXECUTED
    proposal.reviewed_by = actor if getattr(actor, "is_authenticated", False) else None
    proposal.reviewed_at = timezone.now()
    proposal.execution_result = result_msg
    proposal.save(update_fields=["status", "reviewed_by", "reviewed_at", "execution_result"])
    return True, result_msg


def reject_proposal(*, proposal: AgentActionProposal, actor, membership: FarmMembership) -> bool:
    if proposal.farm_id != membership.farm_id:
        raise PermissionError("Cross-tenant proposal rejection forbidden.")
    if not (membership.can_manage_operations or membership.can_manage_farm):
        raise PermissionError("Insufficient RBAC role to reject proposals.")
    if proposal.status != AgentActionProposal.Status.PENDING:
        return False
    proposal.status = AgentActionProposal.Status.REJECTED
    proposal.reviewed_by = actor if getattr(actor, "is_authenticated", False) else None
    proposal.reviewed_at = timezone.now()
    proposal.execution_result = str(_("Rejected by operator."))
    proposal.save(update_fields=["status", "reviewed_by", "reviewed_at", "execution_result"])
    return True
