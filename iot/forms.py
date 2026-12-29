from django import forms
from django.utils.translation import gettext_lazy as _

from iot.models import ActuatorCommand, AutomationRule, IoTDevice
from website.forms import _apply_control_classes
from website.models import Parcel


class IoTDeviceForm(forms.ModelForm):
    class Meta:
        model = IoTDevice
        fields = ("name", "device_eui", "device_type", "protocol", "parcel", "firmware_version")

    def __init__(self, *args, farm=None, **kwargs):
        super().__init__(*args, **kwargs)
        if farm is not None:
            self.fields["parcel"].queryset = Parcel.objects.filter(farm=farm)
        self.fields["parcel"].empty_label = _("Whole Orchard (No Specific Parcel)")
        self.fields["name"].widget.attrs["placeholder"] = _("e.g. Soil Moisture Node — North Block")
        self.fields["device_eui"].widget.attrs["placeholder"] = _("e.g. SOIL-01-A1 or DevEUI")
        _apply_control_classes(self)


class AutomationRuleForm(forms.ModelForm):
    class Meta:
        model = AutomationRule
        fields = (
            "name",
            "parcel",
            "target_device",
            "metric",
            "operator",
            "threshold",
            "action_type",
            "duration_minutes",
            "cooldown_minutes",
        )

    def __init__(self, *args, farm=None, **kwargs):
        super().__init__(*args, **kwargs)
        if farm is not None:
            self.fields["parcel"].queryset = Parcel.objects.filter(farm=farm)
            self.fields["target_device"].queryset = IoTDevice.objects.filter(
                farm=farm,
                device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
                is_active=True,
            )
        self.fields["parcel"].empty_label = _("All Parcels")
        self.fields["target_device"].empty_label = _("Auto-Select Active Valve")
        _apply_control_classes(self)


class ActuatorCommandForm(forms.ModelForm):
    class Meta:
        model = ActuatorCommand
        fields = ("device", "command_type", "duration_minutes", "notes")

    def __init__(self, *args, farm=None, **kwargs):
        super().__init__(*args, **kwargs)
        if farm is not None:
            self.fields["device"].queryset = IoTDevice.objects.filter(
                farm=farm,
                device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
                is_active=True,
            )
        _apply_control_classes(self)
