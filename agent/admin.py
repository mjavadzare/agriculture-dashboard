from django.contrib import admin

from agent.models import AgentActionProposal, AgentRun


@admin.register(AgentRun)
class AgentRunAdmin(admin.ModelAdmin):
    list_display = ("goal", "farm", "provider", "mode", "status", "confidence_score", "latency_ms", "created_date")
    list_filter = ("provider", "mode", "status", "farm")
    search_fields = ("goal", "summary")


@admin.register(AgentActionProposal)
class AgentActionProposalAdmin(admin.ModelAdmin):
    list_display = ("title", "farm", "action_type", "risk_level", "status", "reviewed_by", "created_date")
    list_filter = ("action_type", "risk_level", "status", "farm")
    search_fields = ("title", "rationale")
