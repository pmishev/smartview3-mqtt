"""Reads a SmartView 3 display over serial and sends its readings to MQTT."""
import logging
import os
import signal
import sys
import time

import serial

import recorder
from publisher import Publisher
from readings import BlockReader, Readings

log = logging.getLogger("smartview3")

RETRY_SECONDS = 5


def setting(name, default=None):
    value = os.environ.get(name, "").strip()
    if value:
        return value
    if default is None:
        sys.exit(f"{name} is not set")
    return default


def number(name, default):
    value = setting(name, str(default))
    if not value.isdecimal():
        sys.exit(f"{name} must be a whole number, not {value!r}")
    return int(value)


def read_display(port, publisher, stale_after, record):
    readings = Readings()
    last_seen = {}
    connection = None
    reader = BlockReader()
    port_failed = False

    try:
        while True:
            data = b""
            try:
                if connection is None:
                    connection = serial.Serial(port=port, baudrate=115200, timeout=1)
                    reader = BlockReader()
                    port_failed = False
                    log.info("Reading from %s", port)
                data = connection.read(max(1, connection.in_waiting))
            except (serial.SerialException, OSError) as error:
                if not port_failed:
                    log.error("Can't read from %s (%s), trying again every %s s", port, error, RETRY_SECONDS)
                    port_failed = True
                if connection is not None:
                    connection.close()
                    connection = None
                time.sleep(RETRY_SECONDS)

            for block in reader.feed(data):
                if record:
                    recorder.save_data_block(block)
                result = readings.process(block)
                if result is None:
                    continue
                fuel, values = result
                for sensor, value in values:
                    publisher.publish(sensor, value)
                last_seen[fuel] = time.monotonic()
                publisher.set_available(fuel, True)

            for fuel, seen in last_seen.items():
                if time.monotonic() - seen > stale_after:
                    publisher.set_available(fuel, False)
    finally:
        if connection is not None:
            connection.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

    record = setting("RECORD_DATA", "false").lower() in ("true", "1", "t")
    if record:
        recorder.setup_output("/packet_logs")

    publisher = Publisher(
        host=setting("MQTT_HOST"),
        port=number("MQTT_PORT", 1883),
        user=setting("MQTT_USER", ""),
        # Not trimmed: spaces can be part of a password
        password=os.environ.get("MQTT_PASSWORD", ""),
        prefix=setting("MQTT_PREFIX", "smartview3"),
        discovery_prefix=setting("MQTT_DISCOVERY_PREFIX", "homeassistant"),
    )
    port = setting("SERIAL_PORT", "/dev/ttyUSB0")
    stale_after = number("STALE_AFTER", 300)

    publisher.start()
    try:
        read_display(port, publisher, stale_after, record)
    except KeyboardInterrupt:
        pass
    finally:
        publisher.stop()


if __name__ == "__main__":
    main()
