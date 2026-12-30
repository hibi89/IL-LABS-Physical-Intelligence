import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


@unittest.skipUnless(
    importlib.util.find_spec("unicorn") and importlib.util.find_spec("elftools"),
    "needs ARM emulation dependencies",
)
class LanePackage(unittest.TestCase):
    def test_imports_without_checkout(self):
        from src.pack_replay import modules

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "program.pyz"
            with zipfile.ZipFile(path, "w") as z:
                for name, content in modules("lane_app").items():
                    z.writestr(name, content)
            p = subprocess.run(
                [sys.executable, "-X", "utf8", str(path), "--help"],
                cwd=temp,
                capture_output=True,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn(b"upstream", p.stdout)

    def test_source_and_transport(self):
        from src.race_first import READ, tagged

        raw = READ.pack(2, 4094, 333, 222, -1)
        w, *normal = READ.unpack(tagged(raw, "normal"))
        self.assertEqual(w, 2)
        self.assertEqual([x >> 12 for x in normal], [1, 2, 3, 4])
        self.assertEqual([x & 4095 for x in normal], [4094, 333, 222, 4095])
        for mode, ids in (("rotate", [4, 1, 2, 3]), ("upstream", [1, 2, 3, 4])):
            w, *words = READ.unpack(tagged(raw, mode))
            self.assertEqual(w, 3)
            self.assertEqual([x >> 12 for x in words], ids)
            self.assertEqual([x & 4095 for x in words], [4095, 4094, 333, 222])
