"""Reconstruct backlog independently by walking arrivals, not completions."""

import json, unittest, re
from pathlib import Path

root = Path(__file__).resolve().parents[1]


class Capture(unittest.TestCase):
    def test_table(self):
        source = (root / "src/embedded/journal.c").read_text()
        values = re.findall(
            r"0x([0-9a-f]{8})u", source.split("crc_table[256]={")[1].split("};")[0]
        )
        self.assertEqual(len(values), 256)
        import zlib

        for i, text in enumerate(values):
            self.assertEqual(
                int(text, 16), zlib.crc32(bytes([i]), 0xFFFFFFFF) ^ 0xFFFFFFFF
            )

    def test_arrivals(self):
        for version in [30, 31]:
            r = json.loads((root / f"reports/pd{version}-v1/run.json").read_text())
            self.assertEqual([len(t) for t in r["traces"]], [384, 384, 384, 96])
            self.assertLess(r["static"] + r["stack_mark"], 32768)
            self.assertEqual((r["commands"], r["events"], r["saves"]), (2059, 1664, 22))
            for p, expected in r["timings"].items():
                step = int(p) - r["peaks"]["push"]
                first = {"1": None, "32": None}
                peak = 0
                for stream, blocks in enumerate(r["traces"]):
                    departed = ready = 0
                    for i in range(len(blocks)):
                        while departed < i:
                            read, after = blocks[departed]
                            end = max(ready, departed * step) + read
                            if end >= i * step:
                                break
                            ready = end + after
                            departed += 1
                        waiting = i + 1 - departed
                        peak = max(peak, waiting)
                        for k in first:
                            if first[k] is None and waiting > int(k):
                                first[k] = [stream, i]
                self.assertEqual(
                    expected, {k: dict(first=f, peak=peak) for k, f in first.items()}
                )
