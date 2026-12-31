"""Uses made-up readings, not data from a real home."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from readings import BlockReader, Readings  # noqa: E402

ELECTRICITY_ID = b"\x12\x34"
GAS_ID = b"\x00\x00"
METERING = 0x0702
PREPAYMENT = 0x0705


def block(meter, cluster, *attributes):
    body = b"\x00" + meter + b"\x01" + cluster.to_bytes(2, "little")
    for attribute, encoding, size, value in attributes:
        body += attribute.to_bytes(2, "little") + bytes([0, encoding])
        body += value.to_bytes(size, "little", signed=value < 0)
    escaped = b"".join(bytes([0xF3, b - 0xF0]) if 0xF0 <= b <= 0xF3 else bytes([b]) for b in body)
    return b"\xF1" + escaped + b"\xF2"


def meter_block(watt_hours, meter=ELECTRICITY_ID):
    return block(meter, METERING, (0x0000, 0x25, 6, watt_hours))


def values(result):
    return {sensor.key: value for sensor, value in result[1]}


class BlockReaderTest(unittest.TestCase):
    def test_skips_debug_text_and_joins_pieces(self):
        good = meter_block(1000)
        stream = b"act 3F08\n" + good + b"RAN 1:2\n" + good
        reader = BlockReader()
        found = [b for byte in stream for b in reader.feed(bytes([byte]))]
        self.assertEqual(found, [good, good])

    def test_drops_half_a_block(self):
        good = meter_block(1000)
        self.assertEqual(BlockReader().feed(good[:8] + good), [good])


class ReadingsTest(unittest.TestCase):
    def setUp(self):
        self.readings = Readings()

    def test_any_electricity_meter_id(self):
        for meter in (b"\x99\x57", b"\x12\x34"):
            fuel, _ = result = self.readings.process(meter_block(1234567, meter))
            self.assertEqual(fuel, "electricity")
            self.assertEqual(values(result), {"electricity_meter": 1234.567})

    def test_gas(self):
        fuel, _ = result = self.readings.process(meter_block(500250, GAS_ID))
        self.assertEqual((fuel, values(result)), ("gas", {"gas_meter": 500.25}))

    def test_power_import_and_export(self):
        for watts in (450, -1200, 0):
            result = self.readings.process(block(ELECTRICITY_ID, METERING, (0x0400, 0x2A, 3, watts)))
            self.assertEqual(values(result), {"electricity_power": watts})

    def test_no_value_marker_is_left_out(self):
        result = self.readings.process(block(ELECTRICITY_ID, METERING, (0x0400, 0x2A, 3, -0x800000)))
        self.assertEqual(values(result), {})

    def test_escaped_bytes(self):
        result = self.readings.process(meter_block(0xF0F1F2))
        self.assertEqual(values(result), {"electricity_meter": 15790.578})

    def test_other_data_types_keep_the_readings(self):
        power = (0x0400, 0x2A, 3, 450)
        for other in ((0x0301, 0x21, 2, 1000), (0x0301, 0x99, 2, 1000)):
            result = self.readings.process(block(ELECTRICITY_ID, METERING, power, other))
            self.assertEqual(values(result), {"electricity_power": 450})
        # a known type is read past, an unknown one ends the block
        result = self.readings.process(block(ELECTRICITY_ID, METERING, (0x0301, 0x21, 2, 1000), power))
        self.assertEqual(values(result), {"electricity_power": 450})

    def test_cost(self):
        result = self.readings.process(block(GAS_ID, PREPAYMENT, (0x051C, 0x25, 6, 123456)))
        self.assertEqual(values(result), {"gas_cost_today": 1.23456})

    def test_damaged_blocks(self):
        good = meter_block(1000)
        for end in range(1, len(good) - 1):
            result = self.readings.process(good[:end] + b"\xF2")
            self.assertFalse(result and result[1], good[:end].hex(" "))

    def test_one_bad_meter_reading_is_ignored(self):
        self.readings.process(meter_block(1_000_000))
        self.assertEqual(values(self.readings.process(meter_block(9_000_000))), {})
        self.assertEqual(values(self.readings.process(meter_block(1_000_100))), {"electricity_meter": 1000.1})

    def test_confirmed_change_is_accepted(self):
        self.readings.process(meter_block(1_000_000))
        self.assertEqual(values(self.readings.process(meter_block(0))), {})
        self.assertEqual(values(self.readings.process(meter_block(50))), {"electricity_meter": 0.05})


if __name__ == "__main__":
    unittest.main()
