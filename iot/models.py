"""Tenant-isolated IoT hardware devices, time-series telemetry, automation rules, and actuator queue."""

from decimal import Decimal
import hashlib
import secrets

from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from website.models import Farm, Parcel


class IoTDevice(models.Model):
    """Physical field sensor node or irrigation actuator bound to a Farm and optional Parcel."""

    class DeviceType(models.TextChoices):
        SOIL_PROBE = "soil_probe", _("Soil Moisture & EC/pH Probe")
        WEATHER_STATION = "weather_station", _("Micro-Climate Weather Station")
        IRRIGATION_VALVE = "irrigation_valve", _("Smart Irrigation Valve / Pump")
        LEAF_SENSOR = "leaf_sensor", _("Leaf Wetness & Canopy Sensor")
        FLOW_METER = "flow_meter", _("Water Flow & Pressure Meter")

    class Protocol(models.TextChoices):
        HTTP_WEBHOOK = "http", _("HTTPS REST Webhook")
        MQTT = "mqtt", _("MQTT Gateway Bridge")
        LORAWAN = "lorawan", _("LoRaWAN (TTN / ChirpStack)")
        SIMULATOR = "simulator", _("Virtual Digital Twin")

    class Status(models.TextChoices):
        ONLINE = "online", _("Online")
        OFFLINE = "offline", _("Offline")
        MAINTENANCE = "maintenance", _("Maintenance")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="iot_devices")
    parcel = models.ForeignKey(
        Parcel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="iot_devices",
        verbose_name=_("Land Parcel"),
    )
    name = models.CharField(max_length=120, verbose_name=_("Device Name"))
    device_eui = models.CharField(max_length=64, verbose_name=_("Hardware ID / EUI"))
    device_type = models.CharField(
        max_length=24,
        choices=DeviceType.choices,
        default=DeviceType.SOIL_PROBE,
        verbose_name=_("Device Type"),
    )
    protocol = models.CharField(
        max_length=16,
        choices=Protocol.choices,
        default=Protocol.HTTP_WEBHOOK,
        verbose_name=_("Connectivity Protocol"),
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.ONLINE,
        verbose_name=_("Status"),
    )
    # SHA-256 hash of device ingestion key (`iot_<hex>`) — raw key shown once at provisioning
    key_prefix = models.CharField(max_length=16, editable=False, default="")
    key_hash = models.CharField(max_length=64, unique=True, editable=False, db_index=True)

    firmware_version = models.CharField(max_length=32, blank=True, default="1.0.0", verbose_name=_("Firmware"))
    battery_pct = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        verbose_name=_("Battery (%)"),
    )
    signal_rssi = models.SmallIntegerField(null=True, blank=True, verbose_name=_("Signal RSSI (dBm)"))
    last_seen_at = models.DateTimeField(null=True, blank=True, verbose_name=_("Last Seen"))
    is_active = models.BooleanField(default=True, verbose_name=_("Active"))
    created_date = models.DateTimeField(auto_now_add=True)
    updated_date = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        constraints = [
            models.UniqueConstraint(fields=("farm", "device_eui"), name="unique_farm_device_eui"),
        ]
        verbose_name = _("IoT Device")
        verbose_name_plural = _("IoT Devices")

    def __str__(self):
        return f"{self.name} ({self.device_eui})"

    @staticmethod
    def hash_device_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @classmethod
    def provision(cls, *, farm: Farm, name: str, device_eui: str, **kwargs) -> tuple["IoTDevice", str]:
        """Create a device with a fresh SHA-256 hashed ingestion token returned once."""
        raw_key = f"iot_{secrets.token_urlsafe(28)}"
        device = cls.objects.create(
            farm=farm,
            name=name,
            device_eui=device_eui.strip(),
            key_prefix=raw_key[:12],
            key_hash=cls.hash_device_key(raw_key),
            **kwargs,
        )
        return device, raw_key

    @classmethod
    def authenticate_device_key(cls, raw_key: str) -> "IoTDevice | None":
        if not raw_key or not raw_key.startswith("iot_"):
            return None
        digest = cls.hash_device_key(raw_key.strip())
        return cls.objects.select_related("farm", "parcel").filter(key_hash=digest, is_active=True).first()

    @property
    def is_actuator(self) -> bool:
        return self.device_type == self.DeviceType.IRRIGATION_VALVE


class SensorReading(models.Model):
    """Time-series agronomic telemetry ingested from field IoT nodes."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="sensor_readings")
    parcel = models.ForeignKey(
        Parcel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sensor_readings",
    )
    device = models.ForeignKey(IoTDevice, on_delete=models.CASCADE, related_name="readings")
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True, verbose_name=_("Recorded At"))

    soil_moisture_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        verbose_name=_("Soil Moisture (%)"),
    )
    soil_temp_c = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name=_("Soil Temp (°C)")
    )
    air_temp_c = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, verbose_name=_("Air Temp (°C)")
    )
    air_humidity_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        verbose_name=_("Air Humidity (%)"),
    )
    soil_ec_ds_m = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Soil EC (dS/m)"),
    )
    soil_ph = models.DecimalField(
        max_digits=4,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("14"))],
        verbose_name=_("Soil pH"),
    )
    leaf_wetness_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        verbose_name=_("Leaf Wetness (%)"),
    )
    water_flow_lpm = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name=_("Water Flow (L/min)"),
    )
    battery_pct = models.PositiveSmallIntegerField(null=True, blank=True)
    raw_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-recorded_at",)
        indexes = [
            models.Index(fields=("farm", "-recorded_at")),
            models.Index(fields=("device", "-recorded_at")),
            models.Index(fields=("parcel", "-recorded_at")),
        ]
        verbose_name = _("Sensor Reading")
        verbose_name_plural = _("Sensor Readings")

    def __str__(self):
        return f"{self.device.name} @ {self.recorded_at:%Y-%m-%d %H:%M}"


class AutomationRule(models.Model):
    """Deterministic safety-guarded threshold rule evaluated on incoming telemetry."""

    class Metric(models.TextChoices):
        SOIL_MOISTURE = "soil_moisture_pct", _("Soil Moisture (%)")
        AIR_TEMP = "air_temp_c", _("Air Temperature (°C)")
        SOIL_EC = "soil_ec_ds_m", _("Soil Salinity EC (dS/m)")
        LEAF_WETNESS = "leaf_wetness_pct", _("Leaf Wetness (%)")
        AIR_HUMIDITY = "air_humidity_pct", _("Air Humidity (%)")

    class Operator(models.TextChoices):
        LT = "lt", _("Less than (<)")
        LTE = "lte", _("Less than or equal (≤)")
        GT = "gt", _("Greater than (>)")
        GTE = "gte", _("Greater than or equal (≥)")

    class ActionType(models.TextChoices):
        CREATE_ALERT = "create_alert", _("Create High-Priority Alert")
        QUEUE_IRRIGATION = "queue_irrigation", _("Queue Irrigation Valve Command")
        PROPOSE_AGENT_ACTION = "propose_agent_action", _("Propose Action for Human Approval")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="automation_rules")
    parcel = models.ForeignKey(
        Parcel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="automation_rules",
        verbose_name=_("Target Parcel"),
    )
    target_device = models.ForeignKey(
        IoTDevice,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="automation_rules",
        verbose_name=_("Target Actuator Device"),
    )
    name = models.CharField(max_length=140, verbose_name=_("Rule Name"))
    metric = models.CharField(max_length=32, choices=Metric.choices, verbose_name=_("Telemetry Metric"))
    operator = models.CharField(max_length=8, choices=Operator.choices, default=Operator.LT, verbose_name=_("Condition"))
    threshold = models.DecimalField(max_digits=7, decimal_places=2, verbose_name=_("Threshold Value"))
    action_type = models.CharField(
        max_length=24,
        choices=ActionType.choices,
        default=ActionType.PROPOSE_AGENT_ACTION,
        verbose_name=_("Automated Action"),
    )
    duration_minutes = models.PositiveSmallIntegerField(
        default=25,
        validators=[MinValueValidator(1), MaxValueValidator(180)],
        verbose_name=_("Irrigation Duration (min)"),
    )
    cooldown_minutes = models.PositiveIntegerField(
        default=60,
        validators=[MinValueValidator(5), MaxValueValidator(1440)],
        verbose_name=_("Cooldown (min)"),
    )
    is_enabled = models.BooleanField(default=True, verbose_name=_("Enabled"))
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-is_enabled", "name")
        verbose_name = _("Automation Rule")
        verbose_name_plural = _("Automation Rules")

    def __str__(self):
        return f"{self.name} ({self.metric} {self.operator} {self.threshold})"

    def matches(self, value: Decimal | None) -> bool:
        if value is None:
            return False
        if self.operator == self.Operator.LT:
            return value < self.threshold
        if self.operator == self.Operator.LTE:
            return value <= self.threshold
        if self.operator == self.Operator.GT:
            return value > self.threshold
        if self.operator == self.Operator.GTE:
            return value >= self.threshold
        return False


class ActuatorCommand(models.Model):
    """Audited closed-loop control command dispatched to smart orchard valves/pumps."""

    class CommandType(models.TextChoices):
        OPEN_VALVE = "open_valve", _("Open Irrigation Valve")
        CLOSE_VALVE = "close_valve", _("Close Irrigation Valve")
        START_PUMP = "start_pump", _("Start Pump")
        STOP_PUMP = "stop_pump", _("Stop Pump")
        MIST_COOLING = "mist_cooling", _("Activate Canopy Mist Cooling")

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending Execution")
        DISPATCHED = "dispatched", _("Dispatched to Device")
        EXECUTED = "executed", _("Executed")
        CANCELLED = "cancelled", _("Cancelled")
        FAILED = "failed", _("Failed")

    class Source(models.TextChoices):
        MANUAL = "manual", _("Manual Operator")
        AUTOMATION_RULE = "rule", _("Automation Rule")
        AGENT_APPROVED = "agent_hitl", _("AI Agent (Human Approved)")

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="actuator_commands")
    device = models.ForeignKey(IoTDevice, on_delete=models.CASCADE, related_name="commands")
    command_type = models.CharField(max_length=24, choices=CommandType.choices, verbose_name=_("Command"))
    duration_minutes = models.PositiveSmallIntegerField(
        default=20,
        validators=[MinValueValidator(0), MaxValueValidator(180)],
        verbose_name=_("Duration (min)"),
    )
    parameters = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.MANUAL)
    issued_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    notes = models.CharField(max_length=240, blank=True, default="")
    created_date = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_date",)
        verbose_name = _("Actuator Command")
        verbose_name_plural = _("Actuator Commands")

    def __str__(self):
        return f"{self.get_command_type_display()} -> {self.device.name} [{self.status}]"
