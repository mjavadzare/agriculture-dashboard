from django.urls import path

from iot import views

app_name = "iot"

urlpatterns = [
    path("", views.iot_hub_view, name="hub"),
    path("devices/create/", views.device_create_view, name="device-create"),
    path("devices/<int:pk>/delete/", views.device_delete_view, name="device-delete"),
    path("rules/create/", views.rule_create_view, name="rule-create"),
    path("rules/<int:pk>/toggle/", views.rule_toggle_view, name="rule-toggle"),
    path("commands/issue/", views.command_issue_view, name="command-issue"),
    path("simulate/", views.simulate_telemetry_view, name="simulate"),
]
