import json
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from account.models import APIToken
from agent.models import AgentActionProposal, AgentRun
from agent.services import run_orchard_agent
from iot.models import ActuatorCommand, IoTDevice
from iot.services import ingest_sensor_reading
from website.models import FarmMembership, Parcel, Project
from website.services import ensure_user_has_farm


class AgenticAICopilotAndHitlTests(TestCase):
    def setUp(self):
        self.owner_a = User.objects.create_user(username="ai_owner_a", email="aa@test.io", password="StrongPassA1!")
        self.owner_b = User.objects.create_user(username="ai_owner_b", email="ab@test.io", password="StrongPassB1!")
        self.worker_a = User.objects.create_user(username="ai_worker_a", email="aw@test.io", password="StrongPassW1!")

        self.farm_a = ensure_user_has_farm(self.owner_a, preferred_name="Silver Orchard")
        self.farm_b = ensure_user_has_farm(self.owner_b, preferred_name="Amber Vineyard")
        FarmMembership.objects.create(
            farm=self.farm_a, user=self.worker_a, role=FarmMembership.Role.WORKER, is_active=True
        )

        self.parcel_a = Parcel.objects.create(
            farm=self.farm_a, name="West Apple Block", crop_type="Apple", area_hectares=Decimal("2.10"), tree_count=510
        )
        self.soil_node, _ = IoTDevice.provision(
            farm=self.farm_a,
            parcel=self.parcel_a,
            name="West Soil Probe",
            device_eui="AI-SOIL-01",
            device_type=IoTDevice.DeviceType.SOIL_PROBE,
            battery_pct=19,  # Triggers low-battery alert proposal
        )
        self.valve_node, _ = IoTDevice.provision(
            farm=self.farm_a,
            parcel=self.parcel_a,
            name="West Drip Valve",
            device_eui="AI-VALVE-01",
            device_type=IoTDevice.DeviceType.IRRIGATION_VALVE,
            battery_pct=96,
        )
        # Ingest stressed drought + high fungal wetness reading
        ingest_sensor_reading(
            device=self.soil_node,
            soil_moisture_pct=20.5,
            air_temp_c=19.5,
            air_humidity_pct=88.0,
            leaf_wetness_pct=82.0,
            soil_ec_ds_m=1.4,
            soil_ph=6.9,
            battery_pct=19,
        )

    def test_agent_executes_real_tools_and_enforces_human_in_the_loop_safety(self):
        run = run_orchard_agent(
            farm=self.farm_a,
            goal="Inspect soil moisture, fungal risk, and propose safe actions",
            actor=self.owner_a,
            mode=AgentRun.Mode.COPILOT,
        )
        self.assertEqual(run.status, AgentRun.Status.COMPLETED)
        self.assertEqual(run.provider, AgentRun.Provider.NEURO_SYMBOLIC)
        self.assertGreaterEqual(len(run.tool_trace), 5)

        called_tools = [s["tool"] for s in run.tool_trace]
        self.assertIn("get_farm_telemetry_and_devices", called_tools)
        self.assertIn("compute_precision_agronomy", called_tools)
        self.assertIn("get_orchard_financial_health", called_tools)
        self.assertIn("propose_irrigation_command", called_tools)

        # HITL Safety Invariant: ZERO physical valves opened before explicit human approval!
        self.assertEqual(ActuatorCommand.objects.filter(farm=self.farm_a).count(), 0)
        self.assertEqual(Project.objects.filter(farm=self.farm_a).count(), 0)

        proposals = list(run.proposals.all())
        self.assertGreaterEqual(len(proposals), 2)
        valve_proposal = next(p for p in proposals if p.action_type == AgentActionProposal.ActionType.ACTUATOR_COMMAND)
        spray_proposal = next(p for p in proposals if p.action_type == AgentActionProposal.ActionType.SCHEDULE_OPERATION)

        # Field Worker MUST be blocked (403) from approving proposals
        self.client.force_login(self.worker_a)
        self.client.post(reverse("website:farm-switch"), {"farm_id": self.farm_a.id})
        resp_worker = self.client.post(reverse("agent:proposal-approve", kwargs={"pk": valve_proposal.pk}))
        self.assertEqual(resp_worker.status_code, 403)
        self.assertEqual(ActuatorCommand.objects.filter(farm=self.farm_a).count(), 0)

        # Cross-tenant Owner B MUST get 404 attempting to approve Owner A's proposal
        self.client.force_login(self.owner_b)
        resp_other = self.client.post(reverse("agent:proposal-approve", kwargs={"pk": valve_proposal.pk}))
        self.assertEqual(resp_other.status_code, 404)

        # Owner A approves valve proposal -> atomically queues ActuatorCommand(source=agent_hitl)
        self.client.force_login(self.owner_a)
        resp_approve = self.client.post(reverse("agent:proposal-approve", kwargs={"pk": valve_proposal.pk}))
        self.assertRedirects(resp_approve, reverse("agent:copilot"))
        valve_proposal.refresh_from_db()
        self.assertEqual(valve_proposal.status, AgentActionProposal.Status.EXECUTED)
        cmd = ActuatorCommand.objects.get(farm=self.farm_a)
        self.assertEqual(cmd.source, ActuatorCommand.Source.AGENT_APPROVED)
        self.assertEqual(cmd.device_id, self.valve_node.id)

        # Owner A rejects spray proposal -> no Project created
        resp_reject = self.client.post(reverse("agent:proposal-reject", kwargs={"pk": spray_proposal.pk}))
        self.assertRedirects(resp_reject, reverse("agent:copilot"))
        spray_proposal.refresh_from_db()
        self.assertEqual(spray_proposal.status, AgentActionProposal.Status.REJECTED)
        self.assertEqual(Project.objects.filter(farm=self.farm_a).count(), 0)

    def test_advisor_mode_is_strictly_read_only(self):
        run = run_orchard_agent(
            farm=self.farm_a,
            goal="Read-only orchard audit",
            actor=self.owner_a,
            mode=AgentRun.Mode.ADVISOR,
        )
        self.assertEqual(run.status, AgentRun.Status.COMPLETED)
        self.assertEqual(run.proposals.count(), 0)

    def test_live_llm_network_failure_falls_back_gracefully(self):
        with patch("agent.providers.detect_configured_provider", return_value=(AgentRun.Provider.GEMINI, "gemini-2.5-flash")):
            with patch("agent.providers._run_gemini_react", side_effect=RuntimeError("Simulated API timeout")):
                run = run_orchard_agent(farm=self.farm_a, goal="Fallback resilience check", actor=self.owner_a)
                self.assertEqual(run.status, AgentRun.Status.COMPLETED)
                self.assertEqual(run.provider, AgentRun.Provider.NEURO_SYMBOLIC)
                self.assertGreaterEqual(len(run.tool_trace), 4)

    def test_agent_and_iot_openapi_endpoints_and_web_view(self):
        schema = self.client.get("/api/openapi.json").json()
        self.assertIn("/api/v1/iot/telemetry", schema["paths"])
        self.assertIn("/api/v1/agent/runs", schema["paths"])

        _, token_a = APIToken.create_for_user(self.owner_a, name="Agent Mobile")
        headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}

        res_run = self.client.post(
            "/api/v1/agent/runs",
            data=json.dumps({"goal": "API agronomy check", "mode": "copilot"}),
            content_type="application/json",
            **headers,
        )
        self.assertEqual(res_run.status_code, 201)
        body = res_run.json()
        self.assertEqual(body["status"], "completed")
        self.assertGreaterEqual(len(body["proposals"]), 1)

        # Approve one proposal via REST API
        pid = body["proposals"][0]["id"]
        res_app = self.client.post(f"/api/v1/agent/proposals/{pid}/approve", **headers)
        self.assertEqual(res_app.status_code, 200)
        self.assertEqual(res_app.json()["status"], "executed")

        # Verify web copilot hub renders cleanly
        self.client.force_login(self.owner_a)
        web_resp = self.client.get(reverse("agent:copilot"))
        self.assertEqual(web_resp.status_code, 200)
        self.assertContains(web_resp, "agentGoalInput")
