import io, struct, tempfile, unittest
from pathlib import Path
from src.recorder import record, inspect, Hold


class RecorderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "signal.rec"
        self.probes = b"".join(struct.pack("<Q", n) + bytes(256) for n in (0, 64, 128))

    def capture(self, n):
        return record(self.path, bytes(16), 3, io.BytesIO(bytes(n)), self.probes, b"")

    def test_full_and_session(self):
        r = self.capture(96 * 128)
        self.assertEqual((r["status"], r["verified_samples"]), ("complete", 6144))
        with self.assertRaises(Hold):
            inspect(self.path, b"x" * 16, 3)
        with self.assertRaises(FileExistsError):
            self.capture(0)

    def test_short_does_not_pad(self):
        r = self.capture(16 * 128 + 17)
        self.assertEqual(r["uncommitted_input_bytes"], 17)
        self.assertEqual(r["status"], "hold")
        self.assertEqual(inspect(self.path, bytes(16), 3)["verified_frames"], 16)
