from django.urls import path

from agent import views

app_name = "agent"

urlpatterns = [
    path("", views.copilot_hub_view, name="copilot"),
    path("run/", views.copilot_run_view, name="run"),
    path("proposals/<int:pk>/approve/", views.proposal_approve_view, name="proposal-approve"),
    path("proposals/<int:pk>/reject/", views.proposal_reject_view, name="proposal-reject"),
]
