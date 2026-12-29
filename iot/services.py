"""IoT telemetry ingestion pipeline, automation rule evaluator, precision agronomy rollup, and digital-twin simulator."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
import random

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from iot.agronomy import (
    classify_soil_chemistry,
    compute_disease_pressure,
    compute_hargreaves_et0_mm,
    compute_irrigation_plan,
    compute_vpd_kpa,
)
from iot.models import ActuatorCommand, AutomationRule, IoTDevice, SensorReading
from website.models import Farm, OrchardAlert, Parcel
from website.services import fetch_farm_weather, record_activity


@transaction.atomic
def ingest_sensor_reading(
    *,
    device: IoTDevice,
    soil_moisture_pct: Decimal | float | None = None,
    soil_temp_c: Decimal | float | None = None,
    air_temp_c: Decimal | float | None = None,
    air_humidity_pct: Decimal | float | None = None,
    soil_ec_ds_m: Decimal | float | None = None,
    soil_ph: Decimal | float | None = None,
    leaf_wetness_pct: Decimal | float | None = None,
    water_flow_lpm: Decimal | float | None = None,
    battery_pct: int | None = None,
    signal_rssi: int | None = None,
    recorded_at=None,
    raw_payload: dict | None = None,
) -> tuple[SensorReading, list[str]]:
    """Persist incoming sensor telemetry, refresh device heartbeat, and evaluate automation rules."""
    ts = recorded_at or timezone.now()

    def _to_dec(val):
        if val is None or val == "":
            return None
        return Decimal(str(round(float(val), 2)))

    reading = SensorReading.objects.create(
        farm=device.farm,
        parcel=device.parcel,
        device=device,
        recorded_at=ts,
        soil_moisture_pct=_to_dec(soil_moisture_pct),
        soil_temp_c=_to_dec(soil_temp_c),
        air_temp_c=_to_dec(air_temp_c),
        air_humidity_pct=_to_dec(air_humidity_pct),
        soil_ec_ds_m=_to_dec(soil_ec_ds_m),
        soil_ph=_to_dec(soil_ph),
        leaf_wetness_pct=_to_dec(leaf_wetness_pct),
        water_flow_lpm=_to_dec(water_flow_lpm),
        battery_pct=battery_pct,
        raw_payload=raw_payload or {},
    )

    # Update device heartbeat metadata
    update_fields = ["last_seen_at", "status", "updated_date"]
    device.last_seen_at = ts
    device.status = IoTDevice.Status.ONLINE
    if battery_pct is not None:
        device.battery_pct = max(0, min(100, int(battery_pct)))
        update_fields.append("battery_pct")
    if signal_rssi is not None:
        device.signal_rssi = int(signal_rssi)
        update_fields.append("signal_rssi")
    device.save(update_fields=update_fields)

    triggered_events = evaluate_automation_rules(reading)
    return reading, triggered_events


def evaluate_automation_rules(reading: SensorReading) -> list[str]:
    """Evaluate active tenant automation rules with cooldown & frost/safety guardrails."""
    now = timezone.now()
    rules = AutomationRule.objects.filter(farm=reading.farm, is_enabled=True).select_related("target_device", "parcel")
    triggered: list[str] = []

    for rule in rules:
        if rule.parcel_id is not None and rule.parcel_id != reading.parcel_id:
            continue
        if rule.last_triggered_at is not None:
            cooldown_end = rule.last_triggered_at + timedelta(minutes=rule.cooldown_minutes)
            if now < cooldown_end:
                continue

        metric_value = getattr(reading, rule.metric, None)
        if not rule.matches(metric_value):
            continue

        rule.last_triggered_at = now
        rule.save(update_fields=["last_triggered_at"])

        if rule.action_type == AutomationRule.ActionType.CREATE_ALERT:
            OrchardAlert.objects.create(
                farm=reading.farm,
                title=str(_("IoT Rule Triggered: %(rule)s") % {"rule": rule.name}),
                message=str(
                    _("Device '%(device)s' reported %(metric)s = %(val)s (threshold %(op)s %(thr)s).")
                    % {
                        "device": reading.device.name,
                        "metric": rule.get_metric_display(),
                        "val": metric_value,
                        "op": rule.get_operator_display(),
                        "thr": rule.threshold,
                    }
                ),
                severity=OrchardAlert.Severity.WARNING,
                category="iot",
            )
            triggered.append(f"alert:{rule.name}")

        elif rule.action_type == AutomationRule.ActionType.QUEUE_IRRIGATION:
            actuator = rule.target_device
            if actuator is None:
                actuator = IoTDevice.objects.filter(
                    farm=reading.farm,
                    device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
                    is_active=True,
                ).first()
            # Frost safety interlock: never queue irrigation if canopy air temp <= 1.5°C
            if actuator is not None and (reading.air_temp_c is None or reading.air_temp_c > Decimal("1.5")):
                ActuatorCommand.objects.create(
                    farm=reading.farm,
                    device=actuator,
                    command_type=ActuatorCommand.CommandType.OPEN_VALVE,
                    duration_minutes=min(120, rule.duration_minutes),
                    source=ActuatorCommand.Source.AUTOMATION_RULE,
                    notes=str(_("Triggered by rule '%(rule)s' (%(val)s)") % {"rule": rule.name, "val": metric_value}),
                )
                record_activity(
                    reading.farm,
                    None,
                    "iot",
                    _("Automation rule '%(rule)s' queued irrigation on '%(device)s' (%(mins)s min).")
                    % {"rule": rule.name, "device": actuator.name, "mins": rule.duration_minutes},
                )
                triggered.append(f"command:{rule.name}")

        elif rule.action_type == AutomationRule.ActionType.PROPOSE_AGENT_ACTION:
            # Create a Human-in-the-Loop proposal via the agent app if available
            try:
                from agent.models import AgentActionProposal, AgentRun

                actuator = rule.target_device or IoTDevice.objects.filter(
                    farm=reading.farm,
                    device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
                    is_active=True,
                ).first()
                run = AgentRun.objects.create(
                    farm=reading.farm,
                    goal=str(_("Automated Telemetry Watch: %(rule)s") % {"rule": rule.name}),
                    mode=AgentRun.Mode.AUTONOMOUS_WATCH,
                    provider="neuro_symbolic",
                    status=AgentRun.Status.COMPLETED,
                    confidence_score=90,
                    summary=str(
                        _("Telemetry threshold breached on '%(device)s' (%(metric)s = %(val)s). Awaiting operator approval.")
                        % {"device": reading.device.name, "metric": rule.get_metric_display(), "val": metric_value}
                    ),
                    tool_trace=[
                        {
                            "step": 1,
                            "tool": "evaluate_automation_rules",
                            "observation": f"{rule.metric}={metric_value} matched {rule.operator} {rule.threshold}",
                        }
                    ],
                )
                AgentActionProposal.objects.create(
                    farm=reading.farm,
                    run=run,
                    action_type=(
                        AgentActionProposal.ActionType.ACTUATOR_COMMAND
                        if actuator
                        else AgentActionProposal.ActionType.CREATE_ALERT
                    ),
                    title=str(_("Approve Irrigation — %(rule)s") % {"rule": rule.name}),
                    rationale=str(
                        _("Sensor '%(device)s' measured %(metric)s at %(val)s. Recommended safe duration: %(mins)s min.")
                        % {
                            "device": reading.device.name,
                            "metric": rule.get_metric_display(),
                            "val": metric_value,
                            "mins": rule.duration_minutes,
                        }
                    ),
                    risk_level=AgentActionProposal.RiskLevel.MEDIUM,
                    payload={
                        "device_id": actuator.id if actuator else None,
                        "command_type": ActuatorCommand.CommandType.OPEN_VALVE,
                        "duration_minutes": min(120, rule.duration_minutes),
                        "parcel_id": reading.parcel_id,
                    },
                )
                triggered.append(f"proposal:{rule.name}")
            except Exception:
                pass

    return triggered


def dispatch_actuator_command(
    *,
    farm: Farm,
    device: IoTDevice,
    command_type: str,
    duration_minutes: int = 20,
    source: str = ActuatorCommand.Source.MANUAL,
    actor=None,
    notes: str = "",
    parameters: dict | None = None,
) -> ActuatorCommand:
    """Create a safety-capped actuator command and record an audit trail event."""
    if device.farm_id != farm.id:
        raise ValueError("Device does not belong to active farm.")
    safe_duration = max(0, min(180, int(duration_minutes)))
    cmd = ActuatorCommand.objects.create(
        farm=farm,
        device=device,
        command_type=command_type,
        duration_minutes=safe_duration,
        parameters=parameters or {},
        status=ActuatorCommand.Status.PENDING,
        source=source,
        issued_by=actor if getattr(actor, "is_authenticated", False) else None,
        notes=notes[:240],
    )
    record_activity(
        farm,
        actor,
        "iot",
        _("Issued '%(cmd)s' on '%(device)s' (%(mins)s min).")
        % {"cmd": cmd.get_command_type_display(), "device": device.name, "mins": safe_duration},
    )
    return cmd


def compute_farm_precision_analytics(farm: Farm) -> dict:
    """Aggregate live IoT health, FAO-56 ET0/ETc, VPD, moisture stress, disease risk, and chart series."""
    now = timezone.now()
    devices = list(IoTDevice.objects.filter(farm=farm, is_active=True).select_related("parcel"))
    parcels = list(Parcel.objects.filter(farm=farm))
    recent_readings = list(
        SensorReading.objects.filter(farm=farm).select_related("device", "parcel").order_by("-recorded_at")[:60]
    )

    weather_ctx = fetch_farm_weather(farm)
    w_main = weather_ctx["weather"].get("main", {})
    t_min = float(w_main.get("temp_min", 8.0))
    t_max = float(w_main.get("temp_max", 22.0))
    lat = float(farm.latitude) if farm.latitude else 35.0
    et0_mm = compute_hargreaves_et0_mm(t_min, t_max, latitude_deg=lat, day_of_year=now.timetuple().tm_yday)

    # Latest reading per parcel (and farm-wide fallback)
    latest_by_parcel: dict[int, SensorReading] = {}
    for r in recent_readings:
        if r.parcel_id and r.parcel_id not in latest_by_parcel:
            latest_by_parcel[r.parcel_id] = r

    latest_overall = recent_readings[0] if recent_readings else None

    parcel_snapshots = []
    moistures = []
    vpds = []
    disease_scores = []

    for parcel in parcels:
        r = latest_by_parcel.get(parcel.id) or latest_overall
        moisture = float(r.soil_moisture_pct) if (r and r.soil_moisture_pct is not None) else None
        air_t = float(r.air_temp_c) if (r and r.air_temp_c is not None) else float(w_main.get("temp", 16.0))
        air_rh = float(r.air_humidity_pct) if (r and r.air_humidity_pct is not None) else float(w_main.get("humidity", 48.0))
        lw = float(r.leaf_wetness_pct) if (r and r.leaf_wetness_pct is not None) else None
        ec = float(r.soil_ec_ds_m) if (r and r.soil_ec_ds_m is not None) else None
        ph = float(r.soil_ph) if (r and r.soil_ph is not None) else None

        vpd = compute_vpd_kpa(air_t, air_rh)
        irrigation = compute_irrigation_plan(
            area_hectares=parcel.area_hectares,
            soil_moisture_pct=moisture,
            et0_mm=et0_mm,
            irrigation_type=parcel.irrigation_type,
        )
        disease = compute_disease_pressure(air_temp_c=air_t, air_humidity_pct=air_rh, leaf_wetness_pct=lw)
        chemistry = classify_soil_chemistry(ec, ph)

        if moisture is not None:
            moistures.append(moisture)
        vpds.append(vpd)
        disease_scores.append(disease["score"])

        parcel_snapshots.append(
            {
                "parcel_id": parcel.id,
                "parcel_name": parcel.name,
                "crop_type": parcel.crop_type,
                "area_hectares": float(parcel.area_hectares),
                "irrigation_type": parcel.get_irrigation_type_display(),
                "soil_moisture_pct": moisture,
                "air_temp_c": round(air_t, 1),
                "air_humidity_pct": round(air_rh, 1),
                "leaf_wetness_pct": lw,
                "soil_ec_ds_m": ec,
                "soil_ph": ph,
                "vpd_kpa": vpd,
                "irrigation": irrigation,
                "disease": disease,
                "chemistry": chemistry,
                "last_reading_at": r.recorded_at.isoformat() if r else None,
            }
        )

    # Chart.js 12-point telemetry timeline (oldest -> newest)
    chart_points = list(reversed(recent_readings[:12]))
    chart_labels = [r.recorded_at.strftime("%H:%M") for r in chart_points]
    chart_moisture = [float(r.soil_moisture_pct) if r.soil_moisture_pct is not None else None for r in chart_points]
    chart_temp = [float(r.air_temp_c) if r.air_temp_c is not None else None for r in chart_points]
    chart_vpd = [
        compute_vpd_kpa(float(r.air_temp_c), float(r.air_humidity_pct))
        if (r.air_temp_c is not None and r.air_humidity_pct is not None)
        else None
        for r in chart_points
    ]

    online_count = sum(1 for d in devices if d.status == IoTDevice.Status.ONLINE)
    low_battery_count = sum(1 for d in devices if d.battery_pct is not None and d.battery_pct < 25)
    avg_moisture = round(sum(moistures) / len(moistures), 1) if moistures else None
    avg_vpd = round(sum(vpds) / len(vpds), 2) if vpds else compute_vpd_kpa(
        float(w_main.get("temp", 16.0)), float(w_main.get("humidity", 48.0))
    )
    peak_disease = max(disease_scores) if disease_scores else 0

    return {
        "device_count": len(devices),
        "online_device_count": online_count,
        "low_battery_count": low_battery_count,
        "reading_count_24h": SensorReading.objects.filter(farm=farm, recorded_at__gte=now - timedelta(hours=24)).count(),
        "et0_mm": et0_mm,
        "avg_soil_moisture": avg_moisture,
        "avg_vpd_kpa": avg_vpd,
        "peak_disease_score": peak_disease,
        "parcel_snapshots": parcel_snapshots,
        "chart_data": {
            "labels": chart_labels,
            "moisture": chart_moisture,
            "temperature": chart_temp,
            "vpd": chart_vpd,
            "moisture_label": str(_("Soil Moisture (%)")),
            "temp_label": str(_("Canopy Temp (°C)")),
            "vpd_label": str(_("VPD (kPa)")),
        },
    }


def simulate_field_telemetry(farm: Farm, actor=None) -> dict:
    """Bootstrap demo digital-twin devices (if none exist) and ingest realistic field telemetry."""
    parcels = list(Parcel.objects.filter(farm=farm))
    devices = list(IoTDevice.objects.filter(farm=farm, is_active=True))

    created_devices = 0
    if not devices:
        first_parcel = parcels[0] if parcels else None
        second_parcel = parcels[1] if len(parcels) > 1 else first_parcel

        soil_node, _k1 = IoTDevice.provision(
            farm=farm,
            parcel=first_parcel,
            name=str(_("Soil Moisture & EC Probe — Node A1")),
            device_eui=f"SOIL-{farm.id:02d}-A1",
            device_type=IoTDevice.DeviceType.SOIL_PROBE,
            protocol=IoTDevice.Protocol.LORAWAN,
            battery_pct=88,
            signal_rssi=-74,
        )
        canopy_node, _k2 = IoTDevice.provision(
            farm=farm,
            parcel=second_parcel,
            name=str(_("Canopy Micro-Climate & Leaf Station — B1")),
            device_eui=f"CLIM-{farm.id:02d}-B1",
            device_type=IoTDevice.DeviceType.LEAF_SENSOR,
            protocol=IoTDevice.Protocol.MQTT,
            battery_pct=93,
            signal_rssi=-66,
        )
        valve_node, _k3 = IoTDevice.provision(
            farm=farm,
            parcel=first_parcel,
            name=str(_("Smart Drip Valve Controller — Main Line")),
            device_eui=f"VALV-{farm.id:02d}-V1",
            device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
            protocol=IoTDevice.Protocol.MQTT,
            battery_pct=97,
            signal_rssi=-61,
        )
        devices = [soil_node, canopy_node, valve_node]
        created_devices = 3

        # Seed a default Human-in-the-Loop drought-guard rule
        if not AutomationRule.objects.filter(farm=farm).exists():
            AutomationRule.objects.create(
                farm=farm,
                parcel=first_parcel,
                target_device=valve_node,
                name=str(_("Low Soil Moisture Drought Guard")),
                metric=AutomationRule.Metric.SOIL_MOISTURE,
                operator=AutomationRule.Operator.LT,
                threshold=Decimal("28.00"),
                action_type=AutomationRule.ActionType.PROPOSE_AGENT_ACTION,
                duration_minutes=30,
                cooldown_minutes=60,
            )

    ingested = 0
    triggered_all: list[str] = []
    now = timezone.now()

    for idx, dev in enumerate(devices):
        if dev.is_actuator:
            continue
        # Generate realistic orchard telemetry with mild moisture stress on Node 0 for actionable demos
        base_moisture = 26.4 if idx == 0 else 39.5
        moisture = round(base_moisture + random.uniform(-2.2, 2.5), 2)
        air_t = round(18.5 + random.uniform(-2.0, 4.5), 2)
        air_rh = round(52.0 + random.uniform(-8.0, 16.0), 2)
        soil_t = round(air_t - 2.8, 2)
        ec = round(1.35 + random.uniform(-0.2, 0.85), 2)
        ph = round(6.85 + random.uniform(-0.35, 0.45), 2)
        leaf_wet = round(24.0 + random.uniform(0.0, 38.0), 2)
        batt = max(18, (dev.battery_pct or 90) - random.randint(0, 1))

        _reading, triggers = ingest_sensor_reading(
            device=dev,
            soil_moisture_pct=moisture,
            soil_temp_c=soil_t,
            air_temp_c=air_t,
            air_humidity_pct=air_rh,
            soil_ec_ds_m=ec,
            soil_ph=ph,
            leaf_wetness_pct=leaf_wet,
            battery_pct=batt,
            signal_rssi=-68 - random.randint(0, 14),
            recorded_at=now - timedelta(minutes=idx * 3),
            raw_payload={"source": "digital_twin_simulator"},
        )
        ingested += 1
        triggered_all.extend(triggers)

    record_activity(
        farm,
        actor,
        "iot",
        _("Ingested %(count)s live IoT telemetry packets.") % {"count": ingested},
    )
    return {"created_devices": created_devices, "ingested_readings": ingested, "triggered": triggered_all}
