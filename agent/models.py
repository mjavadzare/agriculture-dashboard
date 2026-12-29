"""Tenant-isolated Agentic AI runs, tool-call reasoning traces, and Human-in-the-Loop action proposals."""

from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from website.models import Farm


class AgentRun(models.Model):
    """Auditable record of a multi-step Agentic AI reasoning session for a Farm."""

    class Mode(models.TextChoices):
        COPILOT = "copilot", _("Interactive Copilot (HITL)")
        ADVISOR = "advisor", _("Read-Only Agronomic Audit")
        AUTONOMOUS_WATCH = "autonomous_watch", _("Telemetry Watch Trigger")

    class Provider(models.TextChoices):
        GEMINI = "gemini", _("Google Gemini (Tool Calling)")
        OPENAI_COMPATIBLE = "openai_compatible", _("OpenAI-Compatible / Ollama")
        NEURO_SYMBOLIC = "neuro_symbolic", _("Built-in Precision Agronomy Engine")

    class Status(models.TextChoices):
        RUNNING = "running", _("Running")
        COMPLETED = "completed", _("Completed")
        FAILED = "failed", _("Failed")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="agent_runs")
    initiated_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    goal = models.CharField(max_length=300, verbose_name=_("Mission / Question"))
    mode = models.CharField(max_length=24, choices=Mode.choices, default=Mode.COPILOT, verbose_name=_("Agent Mode"))
    provider = models.CharField(
        max_length=24,
        choices=Provider.choices,
        default=Provider.NEURO_SYMBOLIC,
        verbose_name=_("Reasoning Engine"),
    )
    model_name = models.CharField(max_length=80, blank=True, default="precision-agronomy-v1")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RUNNING)
    confidence_score = models.PositiveSmallIntegerField(
        default=85,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name=_("Confidence (%)"),
    )
    summary = models.TextField(blank=True, default="", verbose_name=_("Executive Synthesis"))
    tool_trace = models.JSONField(default=list, blank=True, verbose_name=_("Tool Execution Trace"))
    latency_ms = models.PositiveIntegerField(default=0)
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_date",)
        verbose_name = _("AI Agent Run")
        verbose_name_plural = _("AI Agent Runs")

    def __str__(self):
        return f"[{self.provider}] {self.goal[:60]} ({self.status})"


class AgentActionProposal(models.Model):
    """Concrete, safety-gated operational action proposed by the AI Agent awaiting human approval."""

    class ActionType(models.TextChoices):
        ACTUATOR_COMMAND = "actuator_command", _("IoT Irrigation / Actuator Command")
        SCHEDULE_OPERATION = "schedule_operation", _("Schedule Orchard Operation")
        CREATE_ALERT = "create_alert", _("Publish Orchard Alert")

    class RiskLevel(models.TextChoices):
        LOW = "low", _("Low Risk")
        MEDIUM = "medium", _("Medium Risk")
        HIGH = "high", _("High Risk")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending Approval")
        EXECUTED = "executed", _("Approved & Executed")
        REJECTED = "rejected", _("Rejected")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="agent_proposals")
    run = models.ForeignKey(AgentRun, on_delete=models.CASCADE, related_name="proposals")
    action_type = models.CharField(max_length=24, choices=ActionType.choices, verbose_name=_("Action Type"))
    title = models.CharField(max_length=180, verbose_name=_("Proposed Action"))
    rationale = models.TextField(verbose_name=_("Agronomic Rationale"))
    risk_level = models.CharField(max_length=12, choices=RiskLevel.choices, default=RiskLevel.LOW)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_proposals")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    execution_result = models.TextField(blank=True, default="")
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_date",)
        verbose_name = _("AI Action Proposal")
        verbose_name_plural = _("AI Action Proposals")

    def __str__(self):
        return f"{self.title} [{self.status}]"
