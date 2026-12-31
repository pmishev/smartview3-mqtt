"""Turns the bytes from the display into checked readings."""
import logging

import decoder
from sensors import BY_SOURCE, ELECTRICITY, GAS

log = logging.getLogger(__name__)

BLOCK_START = 0xF1
BLOCK_END = 0xF2
MAX_BLOCK = 1024
# The gas readings always use this ID. The electricity meter's ID differs
# between homes and can change, so every other ID counts as electricity.
GAS_ID = b"\x00\x00"
MAX_POWER = 100_000
# "No value" markers, by data type
NO_VALUE = {
    decoder.Encodings.int_24.value: -0x800000,
    decoder.Encodings.uint_24.value: 0xFFFFFF,
    decoder.Encodings.uint_32.value: 0xFFFFFFFF,
    decoder.Encodings.uint_48.value: 0xFFFFFFFFFFFF,
}


class BlockReader:
    """Collects bytes and returns complete data blocks, skipping debug text."""

    def __init__(self):
        self._buffer = None

    def feed(self, data: bytes) -> list[bytes]:
        blocks = []
        for byte in data:
            if byte == BLOCK_START:
                # Never occurs inside a block, so a half-received one is dropped
                self._buffer = bytearray([byte])
            elif self._buffer is not None:
                self._buffer.append(byte)
                if byte == BLOCK_END:
                    blocks.append(bytes(self._buffer))
                    self._buffer = None
                elif len(self._buffer) > MAX_BLOCK:
                    self._buffer = None
        return blocks


class Readings:
    """Decodes blocks and leaves out values that can't be right."""

    def __init__(self):
        self._last = {}
        self._doubtful = {}

    def process(self, block: bytes):
        """Returns (fuel, [(sensor, value), ...]), or None if there are no readings."""
        try:
            data = decoder.decode_data_block(block)
            if not data or data[0] != 0x00:
                return None
            decoded = decoder.value_decoder(data)
        except (IndexError, UnicodeDecodeError):
            decoded = None
        if decoded is None:
            log.warning("Skipped a damaged or unknown block: %s", block.hex(" "))
            return None

        if decoded["cluster"] not in (decoder.Cluster.metering.value, decoder.Cluster.prepayment.value):
            return None

        fuel = GAS if decoded["meter"] == GAS_ID else ELECTRICITY
        values = []
        for attribute, item in decoded["parameters"].items():
            sensor = BY_SOURCE.get((fuel, decoded["cluster"], attribute))
            raw = item["value"]
            if sensor is None or not isinstance(raw, int) or raw == NO_VALUE.get(item["type"]):
                continue
            value = round(raw / sensor.divisor, 5) if sensor.divisor != 1 else raw
            if self._believable(sensor, value):
                values.append((sensor, value))
        return fuel, values

    def _believable(self, sensor, value) -> bool:
        if sensor.device_class == "power":
            return abs(value) <= MAX_POWER
        if sensor.max_step is None:
            return True

        def follows(previous):
            return previous is None or 0 <= value - previous <= sensor.max_step

        # A jump is only accepted once the next reading agrees with it, so one
        # bad value can't distort the Energy dashboard.
        doubtful = self._doubtful.pop(sensor.key, None)
        if follows(self._last.get(sensor.key)) or (doubtful is not None and follows(doubtful)):
            self._last[sensor.key] = value
            return True
        log.warning("%s jumped from %s to %s, waiting for the next reading to confirm it",
                    sensor.name, self._last[sensor.key], value)
        self._doubtful[sensor.key] = value
        return False
