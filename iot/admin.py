from django.contrib import admin

from iot.models import ActuatorCommand, AutomationRule, IoTDevice, SensorReading


@admin.register(IoTDevice)
class IoTDeviceAdmin(admin.ModelAdmin):
    list_display = ("name", "farm", "parcel", "device_eui", "device_type", "protocol", "status", "battery_pct", "last_seen_at")
    list_filter = ("device_type", "protocol", "status", "farm")
    search_fields = ("name", "device_eui", "key_prefix")


@admin.register(SensorReading)
class SensorReadingAdmin(admin.ModelAdmin):
    date_hierarchy = "recorded_at"
    list_display = ("device", "farm", "parcel", "soil_moisture_pct", "air_temp_c", "air_humidity_pct", "soil_ec_ds_m", "recorded_at")
    list_filter = ("farm", "device")


@admin.register(AutomationRule)
class AutomationRuleAdmin(admin.ModelAdmin):
    list_display = ("name", "farm", "metric", "operator", "threshold", "action_type", "is_enabled", "last_triggered_at")
    list_filter = ("metric", "action_type", "is_enabled", "farm")


@admin.register(ActuatorCommand)
class ActuatorCommandAdmin(admin.ModelAdmin):
    list_display = ("device", "farm", "command_type", "duration_minutes", "status", "source", "created_date")
    list_filter = ("status", "source", "command_type", "farm")
