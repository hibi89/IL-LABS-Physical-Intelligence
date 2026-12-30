import unittest, json
from src.live import feed, initial
from src.wide import make
from src.station import open_db, restore, version


class TestLive(unittest.TestCase):
    def test_boundary(self):
        x = make(1720, n=4)[0].tolist()
        ref = feed(initial(), x, "capture", finish=True)
        self.assertTrue(ref)
        for i in range(50):
            s = initial()
            a = feed(s, x[:i], "capture")
            s = json.loads(json.dumps(s))
            self.assertEqual(a + feed(s, x[i:], "capture", finish=True), ref)

    def test_tail(self):
        self.assertEqual(
            feed(initial(), [0, 1500], finish=True)[0]["reason"], "truncated"
        )

    def test_unknown(self):
        db = open_db(":memory:")
        with self.assertRaises(ValueError):
            restore(db, 99)
        self.assertEqual(version(db), 0)
        db.close()
