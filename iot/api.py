"""OpenAPI 3.1 IoT & Precision Agriculture endpoints (User API + Hardware Device Webhook API)."""

from datetime import datetime
from decimal import Decimal
from typing import Optional

from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router, Schema, Status
from ninja.errors import HttpError
from ninja.security import APIKeyHeader

from iot.models import ActuatorCommand, AutomationRule, IoTDevice, SensorReading
from iot.services import (
    compute_farm_precision_analytics,
    dispatch_actuator_command,
    ingest_sensor_reading,
    simulate_field_telemetry,
)
from website.api import AUTH_METHODS, _require_api_permission, _resolve_api_tenant
from website.models import Parcel


class DeviceKeyAuth(APIKeyHeader):
    """Hardware-level authentication via `X-Device-Key: iot_...` for ESP32 / LoRaWAN / MQTT bridges."""

    param_name = "X-Device-Key"

    def authenticate(self, request, key: str):
        return IoTDevice.authenticate_device_key(key)


device_auth = DeviceKeyAuth()
iot_router = Router(tags=["IoT & Precision Ag"])


# =========================================================================
# Schemas
# =========================================================================


class DeviceCreateIn(Schema):
    name: str
    device_eui: str
    device_type: str = IoTDevice.DeviceType.SOIL_PROBE
    protocol: str = IoTDevice.Protocol.HTTP_WEBHOOK
    parcel_id: Optional[int] = None
    firmware_version: str = "1.0.0"


class DeviceOut(Schema):
    id: int
    name: str
    device_eui: str
    device_type: str
    protocol: str
    status: str
    parcel_id: Optional[int]
    key_prefix: str
    battery_pct: Optional[int]
    signal_rssi: Optional[int]
    last_seen_at: Optional[datetime]


class DeviceProvisionedOut(DeviceOut):
    raw_device_key: str


class TelemetryIn(Schema):
    soil_moisture_pct: Optional[Decimal] = None
    soil_temp_c: Optional[Decimal] = None
    air_temp_c: Optional[Decimal] = None
    air_humidity_pct: Optional[Decimal] = None
    soil_ec_ds_m: Optional[Decimal] = None
    soil_ph: Optional[Decimal] = None
    leaf_wetness_pct: Optional[Decimal] = None
    water_flow_lpm: Optional[Decimal] = None
    battery_pct: Optional[int] = None
    signal_rssi: Optional[int] = None
    raw_payload: dict = {}


class TelemetryAckOut(Schema):
    reading_id: int
    device_id: int
    recorded_at: datetime
    triggered_rules: list[str]


class ActuatorCommandIn(Schema):
    device_id: int
    command_type: str = ActuatorCommand.CommandType.OPEN_VALVE
    duration_minutes: int = 20
    notes: str = ""


class ActuatorCommandOut(Schema):
    id: int
    device_id: int
    device_name: str
    command_type: str
    duration_minutes: int
    status: str
    source: str
    notes: str
    created_date: datetime


class CommandAckIn(Schema):
    status: str = ActuatorCommand.Status.EXECUTED
    notes: str = ""


class AutomationRuleIn(Schema):
    name: str
    parcel_id: Optional[int] = None
    target_device_id: Optional[int] = None
    metric: str = AutomationRule.Metric.SOIL_MOISTURE
    operator: str = AutomationRule.Operator.LT
    threshold: Decimal
    action_type: str = AutomationRule.ActionType.PROPOSE_AGENT_ACTION
    duration_minutes: int = 25
    cooldown_minutes: int = 60


class AutomationRuleOut(Schema):
    id: int
    name: str
    parcel_id: Optional[int]
    target_device_id: Optional[int]
    metric: str
    operator: str
    threshold: Decimal
    action_type: str
    duration_minutes: int
    cooldown_minutes: int
    is_enabled: bool


# =========================================================================
# User-Authenticated Tenant Management Endpoints
# =========================================================================


@iot_router.get("/devices", response=list[DeviceOut], auth=AUTH_METHODS)
def list_devices(request):
    farm, _ = _resolve_api_tenant(request)
    return list(IoTDevice.objects.filter(farm=farm, is_active=True))


@iot_router.post("/devices", response={201: DeviceProvisionedOut}, auth=AUTH_METHODS)
def provision_device(request, payload: DeviceCreateIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    parcel = get_object_or_404(Parcel, pk=payload.parcel_id, farm=farm) if payload.parcel_id else None
    if IoTDevice.objects.filter(farm=farm, device_eui=payload.device_eui.strip()).exists():
        raise HttpError(400, "A device with this Hardware ID / EUI already exists in this farm.")
    device, raw_key = IoTDevice.provision(
        farm=farm,
        parcel=parcel,
        name=payload.name,
        device_eui=payload.device_eui,
        device_type=payload.device_type,
        protocol=payload.protocol,
        firmware_version=payload.firmware_version,
    )
    return Status(
        201,
        DeviceProvisionedOut(
            id=device.id,
            name=device.name,
            device_eui=device.device_eui,
            device_type=device.device_type,
            protocol=device.protocol,
            status=device.status,
            parcel_id=device.parcel_id,
            key_prefix=device.key_prefix,
            battery_pct=device.battery_pct,
            signal_rssi=device.signal_rssi,
            last_seen_at=device.last_seen_at,
            raw_device_key=raw_key,
        ),
    )


@iot_router.get("/analytics", auth=AUTH_METHODS)
def precision_analytics(request):
    farm, _ = _resolve_api_tenant(request)
    return compute_farm_precision_analytics(farm)


@iot_router.post("/simulate", auth=AUTH_METHODS)
def trigger_simulation(request):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    return simulate_field_telemetry(farm, actor=request.auth)


@iot_router.get("/rules", response=list[AutomationRuleOut], auth=AUTH_METHODS)
def list_rules(request):
    farm, _ = _resolve_api_tenant(request)
    return list(AutomationRule.objects.filter(farm=farm))


@iot_router.post("/rules", response={201: AutomationRuleOut}, auth=AUTH_METHODS)
def create_rule(request, payload: AutomationRuleIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    parcel = get_object_or_404(Parcel, pk=payload.parcel_id, farm=farm) if payload.parcel_id else None
    target_device = (
        get_object_or_404(IoTDevice, pk=payload.target_device_id, farm=farm)
        if payload.target_device_id
        else None
    )
    rule = AutomationRule.objects.create(
        farm=farm,
        parcel=parcel,
        target_device=target_device,
        name=payload.name,
        metric=payload.metric,
        operator=payload.operator,
        threshold=payload.threshold,
        action_type=payload.action_type,
        duration_minutes=payload.duration_minutes,
        cooldown_minutes=payload.cooldown_minutes,
    )
    return Status(201, rule)


@iot_router.get("/commands", response=list[ActuatorCommandOut], auth=AUTH_METHODS)
def list_commands(request):
    farm, _ = _resolve_api_tenant(request)
    return [
        ActuatorCommandOut(
            id=c.id,
            device_id=c.device_id,
            device_name=c.device.name,
            command_type=c.command_type,
            duration_minutes=c.duration_minutes,
            status=c.status,
            source=c.source,
            notes=c.notes,
            created_date=c.created_date,
        )
        for c in ActuatorCommand.objects.filter(farm=farm).select_related("device")[:50]
    ]


@iot_router.post("/commands", response={201: ActuatorCommandOut}, auth=AUTH_METHODS)
def issue_command(request, payload: ActuatorCommandIn):
    farm, membership = _resolve_api_tenant(request)
    _require_api_permission(membership, "can_manage_operations")
    device = get_object_or_404(IoTDevice, pk=payload.device_id, farm=farm)
    cmd = dispatch_actuator_command(
        farm=farm,
        device=device,
        command_type=payload.command_type,
        duration_minutes=payload.duration_minutes,
        source=ActuatorCommand.Source.MANUAL,
        actor=request.auth,
        notes=payload.notes,
    )
    return Status(
        201,
        ActuatorCommandOut(
            id=cmd.id,
            device_id=cmd.device_id,
            device_name=device.name,
            command_type=cmd.command_type,
            duration_minutes=cmd.duration_minutes,
            status=cmd.status,
            source=cmd.source,
            notes=cmd.notes,
            created_date=cmd.created_date,
        ),
    )


# =========================================================================
# Hardware Edge-Node Endpoints (`X-Device-Key: iot_...`)
# =========================================================================


@iot_router.post("/telemetry", response={201: TelemetryAckOut}, auth=device_auth)
def ingest_telemetry_webhook(request, payload: TelemetryIn):
    """Ingest live sensor payload from an ESP32, LoRaWAN gateway, or MQTT bridge."""
    device: IoTDevice = request.auth
    reading, triggered = ingest_sensor_reading(
        device=device,
        soil_moisture_pct=payload.soil_moisture_pct,
        soil_temp_c=payload.soil_temp_c,
        air_temp_c=payload.air_temp_c,
        air_humidity_pct=payload.air_humidity_pct,
        soil_ec_ds_m=payload.soil_ec_ds_m,
        soil_ph=payload.soil_ph,
        leaf_wetness_pct=payload.leaf_wetness_pct,
        water_flow_lpm=payload.water_flow_lpm,
        battery_pct=payload.battery_pct,
        signal_rssi=payload.signal_rssi,
        raw_payload=payload.raw_payload,
    )
    return Status(
        201,
        TelemetryAckOut(
            reading_id=reading.id,
            device_id=device.id,
            recorded_at=reading.recorded_at,
            triggered_rules=triggered,
        ),
    )


@iot_router.get("/commands/pending", response=list[ActuatorCommandOut], auth=device_auth)
def poll_pending_commands(request):
    """Allow an edge irrigation controller to pull pending commands queued for it."""
    device: IoTDevice = request.auth
    cmds = list(
        ActuatorCommand.objects.filter(
            device=device,
            status=ActuatorCommand.Status.PENDING,
        ).order_by("created_date")
    )
    ActuatorCommand.objects.filter(id__in=[c.id for c in cmds]).update(
        status=ActuatorCommand.Status.DISPATCHED
    )
    return [
        ActuatorCommandOut(
            id=c.id,
            device_id=device.id,
            device_name=device.name,
            command_type=c.command_type,
            duration_minutes=c.duration_minutes,
            status=ActuatorCommand.Status.DISPATCHED,
            source=c.source,
            notes=c.notes,
            created_date=c.created_date,
        )
        for c in cmds
    ]


@iot_router.post("/commands/{command_id}/ack", response=ActuatorCommandOut, auth=device_auth)
def ack_command(request, command_id: int, payload: CommandAckIn):
    """Confirm execution or failure of a dispatched actuator command from the edge controller."""
    device: IoTDevice = request.auth
    cmd = get_object_or_404(ActuatorCommand, pk=command_id, device=device)
    allowed = {ActuatorCommand.Status.EXECUTED, ActuatorCommand.Status.FAILED, ActuatorCommand.Status.CANCELLED}
    if payload.status not in allowed:
        raise HttpError(400, "status must be 'executed', 'failed', or 'cancelled'.")
    cmd.status = payload.status
    cmd.acknowledged_at = timezone.now()
    if payload.notes:
        cmd.notes = payload.notes[:240]
    cmd.save(update_fields=["status", "acknowledged_at", "notes"])
    return ActuatorCommandOut(
        id=cmd.id,
        device_id=device.id,
        device_name=device.name,
        command_type=cmd.command_type,
        duration_minutes=cmd.duration_minutes,
        status=cmd.status,
        source=cmd.source,
        notes=cmd.notes,
        created_date=cmd.created_date,
    )
