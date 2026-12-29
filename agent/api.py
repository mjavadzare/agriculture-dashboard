"""OpenAPI 3.1 Agentic AI Copilot & Human-in-the-Loop endpoints."""

from datetime import datetime
from typing import Any

from django.shortcuts import get_object_or_404
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from agent.models import AgentActionProposal, AgentRun
from agent.providers import detect_configured_provider
from agent.services import approve_and_execute_proposal, reject_proposal, run_orchard_agent
from website.api import AUTH_METHODS, _resolve_api_tenant

agent_router = Router(tags=["Agentic AI Copilot"])


class AgentRunIn(Schema):
    goal: str = "Run full precision agronomy, irrigation, and financial health inspection"
    mode: str = AgentRun.Mode.COPILOT


class ProposalOut(Schema):
    id: int
    action_type: str
    title: str
    rationale: str
    risk_level: str
    payload: dict[str, Any]
    status: str
    execution_result: str
    created_date: datetime


class AgentRunOut(Schema):
    id: int
    goal: str
    mode: str
    provider: str
    model_name: str
    status: str
    confidence_score: int
    summary: str
    tool_trace: list[dict[str, Any]]
    latency_ms: int
    created_date: datetime
    proposals: list[ProposalOut]


def _serialize_run(run: AgentRun) -> AgentRunOut:
    return AgentRunOut(
        id=run.id,
        goal=run.goal,
        mode=run.mode,
        provider=run.provider,
        model_name=run.model_name,
        status=run.status,
        confidence_score=run.confidence_score,
        summary=run.summary,
        tool_trace=run.tool_trace or [],
        latency_ms=run.latency_ms,
        created_date=run.created_date,
        proposals=[
            ProposalOut(
                id=p.id,
                action_type=p.action_type,
                title=p.title,
                rationale=p.rationale,
                risk_level=p.risk_level,
                payload=p.payload or {},
                status=p.status,
                execution_result=p.execution_result,
                created_date=p.created_date,
            )
            for p in run.proposals.all()
        ],
    )


@agent_router.get("/status", auth=AUTH_METHODS)
def agent_engine_status(request):
    farm, _ = _resolve_api_tenant(request)
    provider, model_name = detect_configured_provider()
    return {
        "farm_id": farm.id,
        "active_provider": provider,
        "model_name": model_name,
        "pending_proposals": AgentActionProposal.objects.filter(
            farm=farm, status=AgentActionProposal.Status.PENDING
        ).count(),
    }


@agent_router.get("/runs", response=list[AgentRunOut], auth=AUTH_METHODS)
def list_agent_runs(request):
    farm, _ = _resolve_api_tenant(request)
    runs = AgentRun.objects.filter(farm=farm).prefetch_related("proposals")[:20]
    return [_serialize_run(r) for r in runs]


@agent_router.post("/runs", response={201: AgentRunOut}, auth=AUTH_METHODS)
def create_agent_run(request, payload: AgentRunIn):
    farm, _ = _resolve_api_tenant(request)
    mode = payload.mode if payload.mode in set(AgentRun.Mode.values) else AgentRun.Mode.COPILOT
    run = run_orchard_agent(farm=farm, goal=payload.goal, actor=request.auth, mode=mode)
    run = AgentRun.objects.prefetch_related("proposals").get(pk=run.pk)
    return Status(201, _serialize_run(run))


@agent_router.post("/proposals/{proposal_id}/approve", response=ProposalOut, auth=AUTH_METHODS)
def approve_proposal_api(request, proposal_id: int):
    farm, membership = _resolve_api_tenant(request)
    proposal = get_object_or_404(AgentActionProposal, pk=proposal_id, farm=farm)
    try:
        ok, msg = approve_and_execute_proposal(proposal=proposal, actor=request.auth, membership=membership)
    except PermissionError as exc:
        raise HttpError(403, str(exc)) from exc
    if not ok:
        raise HttpError(400, msg)
    proposal.refresh_from_db()
    return ProposalOut(
        id=proposal.id,
        action_type=proposal.action_type,
        title=proposal.title,
        rationale=proposal.rationale,
        risk_level=proposal.risk_level,
        payload=proposal.payload or {},
        status=proposal.status,
        execution_result=proposal.execution_result,
        created_date=proposal.created_date,
    )


@agent_router.post("/proposals/{proposal_id}/reject", response=ProposalOut, auth=AUTH_METHODS)
def reject_proposal_api(request, proposal_id: int):
    farm, membership = _resolve_api_tenant(request)
    proposal = get_object_or_404(AgentActionProposal, pk=proposal_id, farm=farm)
    try:
        ok = reject_proposal(proposal=proposal, actor=request.auth, membership=membership)
    except PermissionError as exc:
        raise HttpError(403, str(exc)) from exc
    if not ok:
        raise HttpError(400, "Proposal is no longer pending.")
    proposal.refresh_from_db()
    return ProposalOut(
        id=proposal.id,
        action_type=proposal.action_type,
        title=proposal.title,
        rationale=proposal.rationale,
        risk_level=proposal.risk_level,
        payload=proposal.payload or {},
        status=proposal.status,
        execution_result=proposal.execution_result,
        created_date=proposal.created_date,
    )
