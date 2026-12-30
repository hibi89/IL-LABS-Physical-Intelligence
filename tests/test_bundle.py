from pathlib import Path
from tempfile import TemporaryFile
from unittest.mock import patch
import io, json, unittest
from src.bundle import (
    BEGIN,
    META,
    DATA,
    ROW,
    RAW,
    FRAME,
    File,
    Replay,
    packet,
    record,
    split,
    Hold,
    PROBES,
)


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.f = TemporaryFile("w+b", buffering=0)
        self.addCleanup(self.f.close)
        self.key = bytes(range(16))
        self.writer = File(self.f, self.key)
        self.writer.append(record(BEGIN, 2, pos=1559))
        self.writer.append(record(META, 2, bytes(PROBES)))
        self.writer.append(record(DATA, 2, self.blocks(0)))
        self.body = record(
            DATA,
            2,
            self.blocks(16),
            [ROW.pack(5, *([0] * 11))],
            [RAW.pack(6, bytes(20))],
        )

    def blocks(self, at):
        return b"".join(packet(2, n, bytes([n]) * 128) for n in range(at, at + 16))

    def test_no_visible_partial_rows(self):
        p = self.f.tell()
        self.writer.append(self.body)
        self.f.seek(0)
        data = self.f.read()
        for n in (p, p + 1, p + 16, p + 16 + 16 * FRAME + 19, len(data) - 1):
            r = Replay(io.BytesIO(data[:n]), self.key)
            self.assertEqual((r.saved[2], r.rows, r.raw, r.tail), (16, {}, {}, n - p))
            with self.assertRaises(Hold):
                r.fetch(2, 16)
        r = Replay(self.f, self.key)
        self.assertEqual((r.saved[2], len(r.rows), len(r.raw)), (32, 1, 1))
        self.assertFalse(r.complete)
        self.assertEqual(r.fetch(2, 31), packet(2, 31, bytes([31]) * 128))

    def test_split_intermediate_state(self):
        frame, output = split(self.body)
        self.writer.append(frame)
        self.assertEqual(Replay(self.f, self.key).rows, {})
        self.writer.append(output)
        self.assertEqual(len(Replay(self.f, self.key).rows), 1)

    def test_no_retry_after_failed_sync(self):
        with patch("src.bundle.os.fsync", side_effect=OSError("sync")):
            with self.assertRaises(OSError):
                self.writer.append(self.body)
        with self.assertRaises(Hold):
            self.writer.append(self.body)

    def test_corrupt_or_misplaced(self):
        self.writer.append(self.body)
        with self.assertRaises(Hold):
            Replay(self.f, bytes(16))
        self.f.seek(-3, 2)
        self.f.write(b"bad")
        with self.assertRaises(Hold):
            Replay(self.f, self.key)

    def test_published_results(self):
        path = Path(__file__).resolve().parents[1] / "reports"
        costs = json.loads((path / "pd59-v1/run.json").read_text())
        for name, r in costs.items():
            if name == "stress_cell_48":
                self.assertEqual(r["end"][:2], ["hold", "full"])
                continue
            self.assertFalse(r["grade"]["mismatch"])
            self.assertEqual(r["grade"]["held"], 129)
            self.assertEqual(r["published"], 1664 if "cold" in name else 640)
            self.assertEqual(r["end"], [4, 3, 2059, 1])
        cuts = json.loads((path / "pd58-v1/run.json").read_text())
        for r in cuts.values():
            cases = r["cases"]
            self.assertEqual(cases["row"]["confirmed"], cases["tag"]["confirmed"])
            self.assertEqual(
                cases["after"]["confirmed"] - cases["tag"]["confirmed"], r["rows"]
            )
            for item in cases.values():
                self.assertEqual(item["error"][:2], [2, item["saved"]])
                self.assertEqual(item["reused"], item["observed"])
