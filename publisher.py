"""Sends the readings to Home Assistant over MQTT."""
import json
import logging
import threading

import paho.mqtt.client as mqtt

from sensors import ELECTRICITY, GAS

log = logging.getLogger(__name__)

ONLINE = "online"
OFFLINE = "offline"


class Publisher:
    def __init__(self, host, port, user, password, prefix, discovery_prefix):
        self._prefix = prefix
        self._discovery_prefix = discovery_prefix
        self._address = f"{host}:{port}"
        self._status_topic = f"{prefix}/status"
        self._lock = threading.RLock()
        self._sensors = {}
        self._values = {}
        # Off until fresh readings arrive, so old ones on the broker don't look live
        self._fuels = {ELECTRICITY: False, GAS: False}

        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=prefix)
        if user:
            self._client.username_pw_set(user, password)
        # The broker sends this by itself if the program or the NAS goes down
        self._client.will_set(self._status_topic, OFFLINE, qos=1, retain=True)
        self._client.reconnect_delay_set(1, 60)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.connect_async(host, port)

    def start(self):
        self._client.loop_start()

    def stop(self):
        if self._client.is_connected():
            self._client.publish(self._status_topic, OFFLINE, qos=1, retain=True).wait_for_publish(5)
        self._client.disconnect()
        self._client.loop_stop()

    def set_available(self, fuel, available):
        with self._lock:
            if self._fuels.get(fuel) == available:
                return
            self._fuels[fuel] = available
            self._send(self._fuel_topic(fuel), ONLINE if available else OFFLINE)
        log.info("%s readings: %s", fuel.capitalize(), "arriving" if available else "stopped")

    def publish(self, sensor, value):
        with self._lock:
            if sensor.key not in self._sensors:
                self._sensors[sensor.key] = sensor
                self._send_discovery(sensor)
            if self._values.get(sensor.key) != value:
                self._values[sensor.key] = value
                self._send(self._state_topic(sensor), value)

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            if reason_code in ("Bad user name or password", "Not authorized"):
                log.error("MQTT login refused by %s. Check MQTT_USER and MQTT_PASSWORD.", self._address)
            else:
                log.error("MQTT connection refused by %s: %s", self._address, reason_code)
            return
        log.info("Connected to MQTT at %s", self._address)
        # Send everything again, in case the broker has lost it
        with self._lock:
            for sensor in self._sensors.values():
                self._send_discovery(sensor)
                self._send(self._state_topic(sensor), self._values[sensor.key])
            for fuel, available in self._fuels.items():
                self._send(self._fuel_topic(fuel), ONLINE if available else OFFLINE)
            self._send(self._status_topic, ONLINE)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.warning("MQTT connection lost (%s), trying again", reason_code)

    def _send(self, topic, payload):
        # While disconnected nothing is queued: _on_connect sends the latest values
        if self._client.is_connected():
            self._client.publish(topic, payload, qos=1, retain=True)

    def _state_topic(self, sensor):
        return f"{self._prefix}/{sensor.key}"

    def _fuel_topic(self, fuel):
        return f"{self._prefix}/{fuel}/status"

    def _send_discovery(self, sensor):
        config = {
            "name": sensor.name,
            "unique_id": f"{self._prefix}_{sensor.key}",
            "state_topic": self._state_topic(sensor),
            "device_class": sensor.device_class,
            "unit_of_measurement": sensor.unit,
            "suggested_display_precision": sensor.precision,
            "availability": [{"topic": self._status_topic}, {"topic": self._fuel_topic(sensor.fuel)}],
            "availability_mode": "all",
            "device": {
                "identifiers": [self._prefix],
                "name": "Smart meter",
                "manufacturer": "In Home Displays",
                "model": "SmartView 3",
            },
            "origin": {"name": "smartview3-mqtt"},
        }
        if sensor.state_class:
            config["state_class"] = sensor.state_class
        if not sensor.enabled:
            config["enabled_by_default"] = False
        self._send(f"{self._discovery_prefix}/sensor/{self._prefix}/{sensor.key}/config", json.dumps(config))
