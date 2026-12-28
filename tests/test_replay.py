import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest

from src.qia import replay


class Integrity(unittest.TestCase):
    @unittest.skipUnless(Path("reports/smoke/manifest.json").exists(), "run smoke first")
    def test_corruption(self):
        with TemporaryDirectory() as temp:
            out = Path(temp) / "copy"
            shutil.copytree("reports/smoke", out)
            csv = out / "predictions.csv"
            manifest = out / "manifest.json"
            meta = json.loads(manifest.read_text())
            rows = csv.read_text().splitlines()
            # First non-FIFO row. Rehash the file to exercise semantic checks.
            i = 1 + 32 * 5
            row = rows[i]
            for mode in ("missing", "duplicate", "truth", "prediction"):
                with self.subTest(mode=mode):
                    edit = rows.copy()
                    if mode == "missing":
                        edit.pop(i)
                    elif mode == "duplicate":
                        edit.insert(i, row)
                    else:
                        fields = row.split(",")
                        j = -1 if mode == "prediction" else -2
                        fields[j] = str(1 - int(fields[j]))
                        edit[i] = ",".join(fields)
                    csv.write_text("\n".join(edit) + "\n")
                    meta["files"][csv.name] = replay.checksum(csv)
                    manifest.write_text(json.dumps(meta))
                    with self.assertRaises(ValueError):
                        replay.metrics(out, True)
