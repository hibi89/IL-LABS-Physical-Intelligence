from array import array
import io, struct, unittest
from tempfile import TemporaryFile
from unittest.mock import patch
from src.chain_tape import SealedSpool, Prefix, CHUNK, Hold, FRAME
from src.live_spool import PERIOD


class Recovery(unittest.TestCase):
    def setUp(self):
        self.f = TemporaryFile("w+b", buffering=0)
        self.addCleanup(self.f.close)
        cal = b"".join(struct.pack("<Q", i) + bytes(256) for i in (0, 64, 128))
        raw = array("h", range(6144))
        self.spool = SealedSpool(
            self.f,
            3,
            (raw, cal, b""),
            dict(header=0, groups=[[16, 10]] * 6),
            48,
            bytes(16),
        )

    def test_boundaries(self):
        for n in range(7):
            self.spool.advance(n * 16 * PERIOD + 1)
            r = Prefix(self.f, bytes(16), 3)
            self.assertEqual((r.saved, r.tail, len(r)), (n * 16, 0, 6144))
            if n:
                self.assertEqual(r.fetch(n * 16 - 1), self.spool.fetch(n * 16 - 1))
            with self.assertRaises(Hold):
                r.fetch(n * 16)

    def test_partial_and_replacement(self):
        self.spool.advance(97 * PERIOD)
        self.f.seek(0)
        b = self.f.read()
        for cut in [1, FRAME, CHUNK - 1]:
            r = Prefix(io.BytesIO(b[:-cut]), bytes(16), 3)
            self.assertEqual((r.saved, r.tail), (80, CHUNK - cut))
            with self.assertRaises(Hold):
                r.fetch(80)
        with self.assertRaises(Hold):
            Prefix(io.BytesIO(b), b"x" * 16, 3)
        with self.assertRaises(Hold):
            Prefix(io.BytesIO(b[: -3 * CHUNK] + b[-2 * CHUNK :]), bytes(16), 3)

    def test_sync_error(self):
        with patch("src.chain_tape.os.fsync", side_effect=OSError("sync")):
            with self.assertRaises(Hold):
                self.spool.advance(17 * PERIOD)
        self.assertEqual(self.spool.saved, 0)
        self.assertEqual(len(self.spool.q), 16)
        with self.assertRaises(Hold):
            self.spool.fetch(0)
