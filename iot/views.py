"""Tenant-isolated web views for the IoT & Precision Agriculture Observatory."""

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from iot.forms import ActuatorCommandForm, AutomationRuleForm, IoTDeviceForm
from iot.models import ActuatorCommand, AutomationRule, IoTDevice, SensorReading
from iot.services import (
    compute_farm_precision_analytics,
    dispatch_actuator_command,
    simulate_field_telemetry,
)
from website.services import record_activity


@login_required
def iot_hub_view(request):
    farm = request.active_farm
    analytics = compute_farm_precision_analytics(farm)
    devices = IoTDevice.objects.filter(farm=farm, is_active=True).select_related("parcel")
    rules = AutomationRule.objects.filter(farm=farm).select_related("parcel", "target_device")
    commands = ActuatorCommand.objects.filter(farm=farm).select_related("device")[:15]
    readings = SensorReading.objects.filter(farm=farm).select_related("device", "parcel")[:20]

    new_device_key = request.session.pop("newly_created_device_key", None)
    new_device_name = request.session.pop("newly_created_device_name", None)

    context = {
        "analytics": analytics,
        "chart_data_json": json.dumps(analytics["chart_data"], ensure_ascii=False),
        "devices": devices,
        "rules": rules,
        "commands": commands,
        "readings": readings,
        "device_form": IoTDeviceForm(farm=farm),
        "rule_form": AutomationRuleForm(farm=farm),
        "command_form": ActuatorCommandForm(farm=farm),
        "new_device_key": new_device_key,
        "new_device_name": new_device_name,
    }
    return render(request, "iot/hub.html", context)


@login_required
@require_POST
def device_create_view(request):
    if not request.farm_membership.can_manage_operations:
        return HttpResponseForbidden(_("You do not have permission to provision IoT devices."))
    farm = request.active_farm
    form = IoTDeviceForm(request.POST, farm=farm)
    if form.is_valid():
        cd = form.cleaned_data
        if IoTDevice.objects.filter(farm=farm, device_eui=cd["device_eui"].strip()).exists():
            messages.error(request, _("A device with that Hardware ID / EUI already exists in this orchard."))
            return redirect("iot:hub")
        device, raw_key = IoTDevice.provision(
            farm=farm,
            name=cd["name"],
            device_eui=cd["device_eui"],
            device_type=cd["device_type"],
            protocol=cd["protocol"],
            parcel=cd["parcel"],
            firmware_version=cd.get("firmware_version") or "1.0.0",
        )
        request.session["newly_created_device_key"] = raw_key
        request.session["newly_created_device_name"] = device.name
        record_activity(farm, request.user, "iot", _("Provisioned IoT device '%(name)s'.") % {"name": device.name})
        messages.success(
            request,
            _("IoT device '%(name)s' provisioned. Copy its device key now as it will not be shown again.")
            % {"name": device.name},
        )
    else:
        messages.error(request, _("Please check the IoT device details and try again."))
    return redirect("iot:hub")


@login_required
@require_POST
def device_delete_view(request, pk: int):
    if not request.farm_membership.can_manage_operations:
        return HttpResponseForbidden(_("You do not have permission to remove IoT devices."))
    device = get_object_or_404(IoTDevice, pk=pk, farm=request.active_farm)
    name = device.name
    device.delete()
    record_activity(request.active_farm, request.user, "iot", _("Removed IoT device '%(name)s'.") % {"name": name})
    messages.info(request, _("IoT device '%(name)s' removed.") % {"name": name})
    return redirect("iot:hub")


@login_required
@require_POST
def rule_create_view(request):
    if not request.farm_membership.can_manage_operations:
        return HttpResponseForbidden(_("You do not have permission to manage automation rules."))
    form = AutomationRuleForm(request.POST, farm=request.active_farm)
    if form.is_valid():
        rule = form.save(commit=False)
        rule.farm = request.active_farm
        rule.save()
        record_activity(request.active_farm, request.user, "iot", _("Created automation rule '%(name)s'.") % {"name": rule.name})
        messages.success(request, _("Automation rule '%(name)s' saved.") % {"name": rule.name})
    else:
        messages.error(request, _("Please verify the automation rule parameters."))
    return redirect("iot:hub")


@login_required
@require_POST
def rule_toggle_view(request, pk: int):
    if not request.farm_membership.can_manage_operations:
        return HttpResponseForbidden(_("You do not have permission to manage automation rules."))
    rule = get_object_or_404(AutomationRule, pk=pk, farm=request.active_farm)
    rule.is_enabled = not rule.is_enabled
    rule.save(update_fields=["is_enabled"])
    messages.info(
        request,
        _("Automation rule '%(name)s' updated.") % {"name": rule.name},
    )
    return redirect("iot:hub")


@login_required
@require_POST
def command_issue_view(request):
    if not request.farm_membership.can_manage_operations:
        return HttpResponseForbidden(_("You do not have permission to control orchard actuators."))
    form = ActuatorCommandForm(request.POST, farm=request.active_farm)
    if form.is_valid():
        cd = form.cleaned_data
        cmd = dispatch_actuator_command(
            farm=request.active_farm,
            device=cd["device"],
            command_type=cd["command_type"],
            duration_minutes=cd["duration_minutes"],
            source=ActuatorCommand.Source.MANUAL,
            actor=request.user,
            notes=cd.get("notes", ""),
        )
        messages.success(
            request,
            _("Command '%(cmd)s' queued for '%(device)s'.")
            % {"cmd": cmd.get_command_type_display(), "device": cmd.device.name},
        )
    else:
        messages.error(request, _("Please select a valid valve/pump and duration."))
    return redirect("iot:hub")


@login_required
@require_POST
def simulate_telemetry_view(request):
    if not request.farm_membership.can_manage_operations:
        return HttpResponseForbidden(_("You do not have permission to run telemetry simulation."))
    result = simulate_field_telemetry(request.active_farm, actor=request.user)
    messages.success(
        request,
        _("Digital twin ingested %(count)s live sensor readings.") % {"count": result["ingested_readings"]},
    )
    return redirect("iot:hub")
