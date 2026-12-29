#!/usr/bin/env python3
"""Optional MQTT-to-HTTP Edge Gateway Bridge for Classic Orchard IoT.

Forwards JSON telemetry published by ESP32 / LoRaWAN / Mosquitto nodes on topic
`orchard/devices/<device_eui>/telemetry` directly to Classic Orchard's authenticated
`/api/v1/iot/telemetry` ingestion webhook and polls pending actuator commands back to
`orchard/devices/<device_eui>/commands`.

Requirements (edge gateway only):
    pip install paho-mqtt requests

Usage:
    ORCHARD_API_URL=https://app.yourdomain.com \
    MQTT_BROKER=127.0.0.1 \
    DEVICE_KEY_MAP='{"SOIL-01-A1":"iot_your_device_key"}' \
    python scripts/mqtt_bridge.py
"""

from __future__ import annotations

import json
import logging
import os
import time

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("orchard-mqtt-bridge")


def forward_telemetry(api_url: str, device_key: str, payload: dict) -> dict:
    """POST a single sensor JSON payload to Classic Orchard's hardware telemetry endpoint."""
    resp = requests.post(
        f"{api_url.rstrip('/')}/api/v1/iot/telemetry",
        headers={"X-Device-Key": device_key, "Content-Type": "application/json"},
        json=payload,
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def poll_actuator_commands(api_url: str, device_key: str) -> list[dict]:
    """Pull pending irrigation/actuator commands queued for a controller node."""
    resp = requests.get(
        f"{api_url.rstrip('/')}/api/v1/iot/commands/pending",
        headers={"X-Device-Key": device_key},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def main():
    try:
        import paho.mqtt.client as mqtt
    except ImportError as exc:
        raise SystemExit("Install paho-mqtt on your edge gateway: pip install paho-mqtt") from exc

    api_url = os.environ.get("ORCHARD_API_URL", "http://127.0.0.1:8000")
    broker = os.environ.get("MQTT_BROKER", "127.0.0.1")
    port = int(os.environ.get("MQTT_PORT", "1883"))
    key_map: dict[str, str] = json.loads(os.environ.get("DEVICE_KEY_MAP", "{}"))

    def on_connect(client, _userdata, _flags, rc):
        logger.info("Connected to MQTT broker %s:%s (rc=%s)", broker, port, rc)
        client.subscribe("orchard/devices/+/telemetry")

    def on_message(_client, _userdata, msg):
        parts = msg.topic.split("/")
        if len(parts) < 4:
            return
        device_eui = parts[2]
        device_key = key_map.get(device_eui)
        if not device_key:
            logger.warning("Ignoring unknown device_eui=%s (not in DEVICE_KEY_MAP)", device_eui)
            return
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
            ack = forward_telemetry(api_url, device_key, payload)
            logger.info("Forwarded %s -> reading_id=%s triggers=%s", device_eui, ack["reading_id"], ack["triggered_rules"])
        except Exception as err:
            logger.error("Failed forwarding telemetry for %s: %s", device_eui, err)

    client = mqtt.Client()
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(broker, port, keepalive=60)
    client.loop_start()

    try:
        while True:
            for eui, key in key_map.items():
                try:
                    cmds = poll_actuator_commands(api_url, key)
                    for cmd in cmds:
                        client.publish(f"orchard/devices/{eui}/commands", json.dumps(cmd))
                        logger.info("Dispatched command #%s (%s) to MQTT %s", cmd["id"], cmd["command_type"], eui)
                except Exception as err:
                    logger.debug("Command poll skipped for %s: %s", eui, err)
            time.sleep(15)
    except KeyboardInterrupt:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
