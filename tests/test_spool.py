from array import array
from tempfile import TemporaryFile
import unittest
from unittest.mock import patch
from src.signal_tape import Frames, packet, backlog, Hold, HEAD, PROBES
from src.live_spool import PERIOD, Spool
import struct


class SpoolTests(unittest.TestCase):
    def spool(self, capacity=32):
        f = TemporaryFile("w+b", buffering=0)
        self.addCleanup(f.close)
        raw = array("h", range(6144))
        cal = b"".join(struct.pack("<Q", i) + bytes(256) for i in (0, 64, 128))
        return Spool(
            f,
            3,
            (raw, cal, b""),
            dict(header=0, groups=[[16, PERIOD * 10]] * 6),
            capacity,
        )

    def test_release_only_after_sync(self):
        s = self.spool()
        s.advance(17 * PERIOD - 1)
        self.assertEqual((s.arrived, s.saved), (16, 0))
        with self.assertRaises(Hold):
            s.fetch(0)
        s.advance(17 * PERIOD)
        self.assertEqual((s.arrived, s.saved), (17, 16))
        self.assertEqual(s.fetch(0), packet(3, 0, struct.pack("<64h", *range(64))))
        with self.assertRaises(Hold):
            s.fetch(16)
        s.advance(97 * PERIOD)
        self.assertEqual(s.peak, backlog([[16, PERIOD * 10]] * 6)["peak"])
        self.assertEqual(s.saved, 96)
        s.f.seek(0)
        reader = Frames(s.f, 3, s.digest.hexdigest())
        self.assertEqual(reader.fetch(95), s.fetch(95))
        s.f.seek(HEAD.size + PROBES)
        s.f.write(b"X")
        with self.assertRaises(Hold):
            reader.fetch(0)

    def test_overflow(self):
        s = self.spool(15)
        with self.assertRaisesRegex(Hold, "full"):
            s.advance(16 * PERIOD)
        self.assertEqual((s.saved, s.arrived), (0, 15))

    def test_crc_covers_frame_and_stream(self):
        b = bytes(128)
        self.assertNotEqual(packet(2, 0, b), packet(3, 0, b))
        self.assertNotEqual(packet(2, 0, b), packet(2, 1, b))

    def test_fsync_failure_freezes_pending_input(self):
        s = self.spool()
        s.advance(16 * PERIOD)
        saved = list(s.q)
        with patch("src.live_spool.os.fsync", side_effect=OSError("device")):
            with self.assertRaisesRegex(Hold, "write failed"):
                s.advance(17 * PERIOD)
        self.assertEqual(list(s.q), saved)
        self.assertEqual(s.saved, 0)
        with self.assertRaises(Hold):
            s.advance(32 * PERIOD)
        with self.assertRaises(Hold):
            s.fetch(0)

    def test_short_write_never_releases_frame(self):
        s = self.spool()
        with patch.object(s.f, "write", return_value=1):
            with self.assertRaises(Hold):
                s.advance(17 * PERIOD)
        self.assertTrue(s.failed)
        self.assertEqual((s.arrived, s.saved, len(s.q)), (16, 0, 16))
