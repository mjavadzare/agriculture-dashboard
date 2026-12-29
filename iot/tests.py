from decimal import Decimal
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from account.models import APIToken
from iot.agronomy import (
    classify_soil_chemistry,
    compute_disease_pressure,
    compute_hargreaves_et0_mm,
    compute_irrigation_plan,
    compute_vpd_kpa,
)
from iot.models import ActuatorCommand, AutomationRule, IoTDevice, SensorReading
from iot.services import dispatch_actuator_command, ingest_sensor_reading
from website.models import FarmMembership, Parcel
from website.services import ensure_user_has_farm


class PrecisionAgronomyMathTests(TestCase):
    def test_vpd_and_hargreaves_et0_physics(self):
        self.assertEqual(compute_vpd_kpa(20.0, 100.0), 0.0)
        dry_vpd = compute_vpd_kpa(30.0, 30.0)
        humid_vpd = compute_vpd_kpa(20.0, 75.0)
        self.assertGreater(dry_vpd, humid_vpd)
        self.assertGreater(dry_vpd, 2.5)

        summer_et0 = compute_hargreaves_et0_mm(16.0, 34.0, latitude_deg=35.0, day_of_year=172)
        winter_et0 = compute_hargreaves_et0_mm(1.0, 9.0, latitude_deg=35.0, day_of_year=15)
        self.assertGreater(summer_et0, winter_et0)
        self.assertGreater(summer_et0, 4.0)

    def test_irrigation_plan_safety_cap_and_efficiency(self):
        drip_plan = compute_irrigation_plan(
            area_hectares=Decimal("2.0"),
            soil_moisture_pct=20.0,
            et0_mm=5.5,
            irrigation_type="drip",
        )
        flood_plan = compute_irrigation_plan(
            area_hectares=Decimal("2.0"),
            soil_moisture_pct=20.0,
            et0_mm=5.5,
            irrigation_type="flood",
        )
        self.assertEqual(drip_plan["urgency"], "critical")
        self.assertLess(drip_plan["recommended_liters"], flood_plan["recommended_liters"])
        self.assertLessEqual(drip_plan["recommended_minutes"], 120)

    def test_disease_pressure_and_soil_chemistry(self):
        high_risk = compute_disease_pressure(air_temp_c=19.0, air_humidity_pct=92.0, leaf_wetness_pct=85.0)
        low_risk = compute_disease_pressure(air_temp_c=33.0, air_humidity_pct=25.0, leaf_wetness_pct=5.0)
        self.assertEqual(high_risk["level"], "high")
        self.assertEqual(low_risk["level"], "low")

        salty = classify_soil_chemistry(ec_ds_m=3.4, ph=8.2)
        balanced = classify_soil_chemistry(ec_ds_m=1.2, ph=6.8)
        self.assertFalse(salty["healthy"])
        self.assertTrue(balanced["healthy"])


class IoTWebhookIsolationAndControlTests(TestCase):
    def setUp(self):
        self.owner_a = User.objects.create_user(username="iot_owner_a", email="ia@test.io", password="StrongPassA1!")
        self.owner_b = User.objects.create_user(username="iot_owner_b", email="ib@test.io", password="StrongPassB1!")
        self.worker_a = User.objects.create_user(username="iot_worker_a", email="iw@test.io", password="StrongPassW1!")

        self.farm_a = ensure_user_has_farm(self.owner_a, preferred_name="Cypress Grove")
        self.farm_b = ensure_user_has_farm(self.owner_b, preferred_name="Olive Ridge")
        FarmMembership.objects.create(
            farm=self.farm_a, user=self.worker_a, role=FarmMembership.Role.WORKER, is_active=True
        )
        self.parcel_a = Parcel.objects.create(
            farm=self.farm_a, name="North Block", crop_type="Apple", area_hectares=Decimal("1.80"), tree_count=450
        )
        self.soil_node, self.soil_key = IoTDevice.provision(
            farm=self.farm_a,
            parcel=self.parcel_a,
            name="Soil Probe A1",
            device_eui="EUI-SOIL-A1",
            device_type=IoTDevice.DeviceType.SOIL_PROBE,
        )
        self.valve_node, self.valve_key = IoTDevice.provision(
            farm=self.farm_a,
            parcel=self.parcel_a,
            name="Main Drip Valve",
            device_eui="EUI-VALVE-A1",
            device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
        )

    def test_device_key_is_hashed_and_webhook_ingests_telemetry_with_rules(self):
        self.assertNotEqual(self.soil_node.key_hash, self.soil_key)
        self.assertIsNone(IoTDevice.authenticate_device_key("iot_invalid_key"))

        # Reject unauthorized hardware key
        bad_resp = self.client.post(
            "/api/v1/iot/telemetry",
            data=json.dumps({"soil_moisture_pct": "24.5"}),
            content_type="application/json",
            HTTP_X_DEVICE_KEY="iot_forged",
        )
        self.assertEqual(bad_resp.status_code, 401)

        # Configure drought automation rule
        AutomationRule.objects.create(
            farm=self.farm_a,
            parcel=self.parcel_a,
            target_device=self.valve_node,
            name="Drought Auto Valve",
            metric=AutomationRule.Metric.SOIL_MOISTURE,
            operator=AutomationRule.Operator.LT,
            threshold=Decimal("28.00"),
            action_type=AutomationRule.ActionType.QUEUE_IRRIGATION,
            duration_minutes=30,
            cooldown_minutes=60,
        )

        # Frost safety interlock: air_temp_c=1.0 must NOT queue irrigation even if moisture is low
        _, triggers_frost = ingest_sensor_reading(
            device=self.soil_node,
            soil_moisture_pct=21.0,
            air_temp_c=1.0,
            air_humidity_pct=70.0,
        )
        self.assertEqual(triggers_frost, [])
        self.assertEqual(ActuatorCommand.objects.filter(farm=self.farm_a).count(), 0)

        # Reset cooldown and post via real HTTP hardware webhook at safe temperature
        AutomationRule.objects.filter(farm=self.farm_a).update(last_triggered_at=None)
        ok_resp = self.client.post(
            "/api/v1/iot/telemetry",
            data=json.dumps(
                {
                    "soil_moisture_pct": "23.5",
                    "air_temp_c": "21.4",
                    "air_humidity_pct": "48.0",
                    "soil_ec_ds_m": "1.35",
                    "soil_ph": "6.8",
                    "battery_pct": 84,
                    "signal_rssi": -71,
                }
            ),
            content_type="application/json",
            HTTP_X_DEVICE_KEY=self.soil_key,
        )
        self.assertEqual(ok_resp.status_code, 201)
        self.assertEqual(SensorReading.objects.filter(farm=self.farm_a).count(), 2)
        self.assertIn("command:Drought Auto Valve", ok_resp.json()["triggered_rules"])

        # Valve polls pending commands -> transitions to dispatched -> ACKs as executed
        poll_resp = self.client.get("/api/v1/iot/commands/pending", HTTP_X_DEVICE_KEY=self.valve_key)
        self.assertEqual(poll_resp.status_code, 200)
        cmds = poll_resp.json()
        self.assertEqual(len(cmds), 1)
        cmd_id = cmds[0]["id"]
        self.assertEqual(cmds[0]["status"], "dispatched")

        ack_resp = self.client.post(
            f"/api/v1/iot/commands/{cmd_id}/ack",
            data=json.dumps({"status": "executed", "notes": "Valve cycled 30m cleanly"}),
            content_type="application/json",
            HTTP_X_DEVICE_KEY=self.valve_key,
        )
        self.assertEqual(ack_resp.status_code, 200)
        self.assertEqual(ack_resp.json()["status"], "executed")

    def test_iot_strict_tenant_isolation_and_rbac(self):
        # Owner B cannot see or delete Owner A's devices
        _, token_b = APIToken.create_for_user(self.owner_b, name="B Token")
        res_b = self.client.get("/api/v1/iot/devices", HTTP_AUTHORIZATION=f"Bearer {token_b}")
        self.assertEqual(res_b.status_code, 200)
        self.assertEqual(len(res_b.json()), 0)

        self.client.force_login(self.owner_b)
        del_resp = self.client.post(reverse("iot:device-delete", kwargs={"pk": self.soil_node.pk}))
        self.assertEqual(del_resp.status_code, 404)
        self.assertTrue(IoTDevice.objects.filter(pk=self.soil_node.pk).exists())

        # Field Worker gets 403 attempting to control actuators or simulate telemetry
        self.client.force_login(self.worker_a)
        self.client.post(reverse("website:farm-switch"), {"farm_id": self.farm_a.id})
        sim_resp = self.client.post(reverse("iot:simulate"))
        self.assertEqual(sim_resp.status_code, 403)

    def test_iot_hub_view_and_digital_twin_simulator(self):
        self.client.force_login(self.owner_a)
        sim_resp = self.client.post(reverse("iot:simulate"))
        self.assertRedirects(sim_resp, reverse("iot:hub"))

        hub_resp = self.client.get(reverse("iot:hub"))
        self.assertEqual(hub_resp.status_code, 200)
        self.assertContains(hub_resp, "iotTelemetryChart")
        self.assertContains(hub_resp, "Soil Probe A1")

        # Manual command dispatch safety cap
        cmd = dispatch_actuator_command(
            farm=self.farm_a, device=self.valve_node, command_type="open_valve", duration_minutes=999
        )
        self.assertEqual(cmd.duration_minutes, 180)
