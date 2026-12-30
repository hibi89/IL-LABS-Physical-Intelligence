from pathlib import Path
import importlib.util
import json
import unittest


def report(number):
    return json.loads(Path(f"reports/pd{number}-v1/run.json").read_text())


class PathEvidence(unittest.TestCase):
    def test_time_multiplexed(self):
        r = report(83)
        self.assertEqual(r["cell"]["delays"]["pilot"], 505 * (16 + 552))
        self.assertAlmostEqual(r["cell"]["reference_pc"], 505 * 552 * 0.01 * 20.5)
        self.assertFalse(r["cell"]["accepted"])
        self.assertEqual(r["pulse"]["class_changes"], 490)
        self.assertEqual(r["swap"]["class_changes"], 0)

    def test_band_boundaries(self):
        r = report(84)
        for mode, n in (("cell", 0), ("swap", 505), ("late", 377), ("pulse", 253)):
            self.assertEqual(r[mode]["refused"], n)
            self.assertEqual(r[mode]["class_changes"], 0)
        self.assertEqual(r["before"]["class_changes"], 491)
        self.assertEqual(r["drift"]["class_changes"], 49)
        self.assertEqual(r["cell"]["all_cpu"], report(81)["cell"]["all_cpu"])


@unittest.skipUnless(
    importlib.util.find_spec("unicorn") and importlib.util.find_spec("elftools"),
    "requires emulator libraries",
)
class AnalogPaths(unittest.TestCase):
    def test_pilot_payload(self):
        from src.pilot_arm import READ, packet, observe, REF
        import struct

        _, ticks = observe(REF)
        self.assertEqual(ticks, [552, 410, 296, 203])
        raw = READ.pack(-1, 1786, -1, 203, 200)
        _, *words = READ.unpack(packet(raw, ticks))
        for i, v in enumerate(words):
            self.assertEqual(struct.unpack("<f", struct.pack("<f", v))[0], v)
            self.assertEqual(v >> 22, i)
            self.assertEqual((v >> 12) & 1023, ticks[i])
        self.assertEqual([v & 4095 for v in words], [1786, 4095, 203, 200])

    def test_all_corner_permutations(self):
        from src.band_arm import corners

        self.assertEqual(corners(), 1104)
