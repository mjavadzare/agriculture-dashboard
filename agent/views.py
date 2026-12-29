"""Tenant-isolated web views for the Agentic AI Agronomy Copilot & Human-in-the-Loop approval center."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from agent.models import AgentActionProposal, AgentRun
from agent.providers import detect_configured_provider
from agent.services import approve_and_execute_proposal, reject_proposal, run_orchard_agent
from iot.services import compute_farm_precision_analytics


@login_required
def copilot_hub_view(request):
    farm = request.active_farm
    provider_code, model_name = detect_configured_provider()
    provider_label = dict(AgentRun.Provider.choices).get(provider_code, provider_code)
    runs = list(AgentRun.objects.filter(farm=farm).prefetch_related("proposals")[:12])
    pending_proposals = list(
        AgentActionProposal.objects.filter(
            farm=farm,
            status=AgentActionProposal.Status.PENDING,
        ).select_related("run")[:20]
    )
    reviewed_proposals = list(
        AgentActionProposal.objects.filter(farm=farm)
        .exclude(status=AgentActionProposal.Status.PENDING)
        .select_related("reviewed_by")[:15]
    )
    iot_summary = compute_farm_precision_analytics(farm)

    quick_missions = [
        _("Analyze soil moisture, VPD, and ET0 across all parcels and propose safe irrigation actions"),
        _("Assess canopy fungal disease pressure and check if wind allows preventive spraying"),
        _("Audit orchard finances, open field operations, and workforce readiness for this week"),
    ]

    context = {
        "provider_code": provider_code,
        "provider_label": provider_label,
        "model_name": model_name,
        "runs": runs,
        "latest_run": runs[0] if runs else None,
        "pending_proposals": pending_proposals,
        "reviewed_proposals": reviewed_proposals,
        "iot_summary": iot_summary,
        "quick_missions": quick_missions,
        "mode_choices": AgentRun.Mode.choices,
    }
    return render(request, "agent/copilot.html", context)


@login_required
@require_POST
def copilot_run_view(request):
    farm = request.active_farm
    goal = (request.POST.get("goal") or "").strip()
    mode = request.POST.get("mode", AgentRun.Mode.COPILOT)
    if mode not in set(AgentRun.Mode.values):
        mode = AgentRun.Mode.COPILOT

    run = run_orchard_agent(farm=farm, goal=goal, actor=request.user, mode=mode)
    if run.status == AgentRun.Status.COMPLETED:
        proposal_count = run.proposals.count()
        messages.success(
            request,
            _("AI Agronomy Copilot finished %(steps)s tool checks and queued %(proposals)s proposal(s) for review.")
            % {"steps": len(run.tool_trace or []), "proposals": proposal_count},
        )
    else:
        messages.error(request, _("AI Agent inspection encountered an issue. Please review the run log."))
    return redirect("agent:copilot")


@login_required
@require_POST
def proposal_approve_view(request, pk: int):
    proposal = get_object_or_404(AgentActionProposal, pk=pk, farm=request.active_farm)
    try:
        ok, msg = approve_and_execute_proposal(
            proposal=proposal,
            actor=request.user,
            membership=request.farm_membership,
        )
    except PermissionError:
        return HttpResponseForbidden(_("You do not have permission to approve and execute AI proposals."))
    if ok:
        messages.success(request, msg)
    else:
        messages.warning(request, msg)
    return redirect("agent:copilot")


@login_required
@require_POST
def proposal_reject_view(request, pk: int):
    proposal = get_object_or_404(AgentActionProposal, pk=pk, farm=request.active_farm)
    try:
        ok = reject_proposal(
            proposal=proposal,
            actor=request.user,
            membership=request.farm_membership,
        )
    except PermissionError:
        return HttpResponseForbidden(_("You do not have permission to reject AI proposals."))
    if ok:
        messages.info(request, _("AI proposal '%(title)s' was rejected.") % {"title": proposal.title})
    return redirect("agent:copilot")
