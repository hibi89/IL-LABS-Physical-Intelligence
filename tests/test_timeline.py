import unittest
from src.bundle import Replay, TICK, Hold, HDR, TIMED, size


class TimelineFormat(unittest.TestCase):
    def test_deltas(self):
        replay = Replay.__new__(Replay)
        replay.deadlines = []
        replay.timeline(TICK.pack(0, 64000), 65536 + 3, 16)
        replay.timeline(TICK.pack(4, 200000), 65536 + 5, 32)
        self.assertEqual(replay.deadlines, [64000, 96000, 128000, 160000, 200000])

    def test_reject(self):
        for n, h, tail in [
            (17, 16, b""),
            (2, 16, TICK.pack(0, 32000)),
            (1, 16, TICK.pack(1, 9)),
            (2, 16, TICK.pack(0, 9) + TICK.pack(0, 10)),
            (2, 16, TICK.pack(0, 9) + TICK.pack(1, 8)),
        ]:
            with self.subTest(tail=tail):
                replay = Replay.__new__(Replay)
                replay.deadlines = []
                with self.assertRaises(Hold):
                    replay.timeline(tail, (len(tail) // 8 << 16) + n, h)

    def test_size(self):
        for stream, pos in [(0, 0), (2, 1 << 16), (2, 385)]:
            with self.assertRaises(Hold):
                size(HDR.pack(b"PI57", TIMED, stream, 16, 0, 0, pos))
        self.assertEqual(size(HDR.pack(b"PI57", TIMED, 2, 16, 0, 0, 65537)), 2120)
