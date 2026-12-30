"""Independent numerical checks using only the exported bench and logs."""

from pathlib import Path
import json, unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "reports"


def report(i):
    return json.loads((ROOT / f"pd{i}-v1" / "run.json").read_text())


class Electrical(unittest.TestCase):
    def test_cost_and_fallback(self):
        r = report(38)
        for mode in ["switch", "continuous", "tolerance"]:
            s = r[mode]
            t = s["transfers"]
            self.assertEqual(t["sample"], 480 * 64)
            self.assertEqual(t["reads"], 5 * t["race"] + 32 * t["save"])
            self.assertEqual(
                t["writes"],
                101 * t["load"] + t["sample"] + t["capture"] + t["race"] + t["save"],
            )
            self.assertEqual(s["arm"] + sum(s["delays"].values()), s["total"])
            self.assertEqual(s["grade"]["diff"], [])
        self.assertEqual(len(r["continuous"]["grade"]["race_wrong"]), 264)
        self.assertLess(r["direct"]["slots"], r["switch"]["arm"])
        self.assertLess(r["switch"]["total"], r["software"]["slots"])
        self.assertEqual(r["restart"]["duplicates"], 48)

    def test_leak(self):
        r = report(39)
        for name in ("nominal", "slow", "loss", "both", "restart"):
            g = r[name]["grade"]
            self.assertEqual(g["diff"], [])
            self.assertEqual(
                g["race_wrong"], [3572, 5099] if name in ("loss", "both") else []
            )
        self.assertEqual(r["restart"]["grade"], r["nominal"]["grade"])

    def test_deck(self):
        # Replay the first captured sample history with implicit trapezoidal
        # integration, without importing the simulator or using its decay table.
        folder = ROOT / "pd39-v1"
        log = json.loads((folder / "first.json").read_text())
        items = [
            line.split()
            for line in (folder / "bench.cir").read_text().splitlines()[1:]
            if line and line[0] not in ".*"
        ]
        parts = {row[0]: row[1:] for row in items}
        self.assertEqual(len(parts), 140)

        def field(prefix, j=2):
            return np.array(
                [float(parts[prefix + str(i)][j].split("=")[-1]) for i in range(16)]
            )

        c = field("Cm")
        d = field("Cd")
        on = field("Ron")
        eye = np.eye(2)
        maps = []
        for a, b, r in zip(c, d, on):
            half = 5e-12 / r * np.array([[-1 / a, 1 / a], [1 / b, -1 / b]])
            maps.append(
                np.linalg.matrix_power(np.linalg.solve(eye - half, eye + half), 4000)
            )
        state = np.zeros((16, 2))
        last = 0
        checked = False
        for t, x in log["history"]:
            if t >= log["latched"]:
                break
            dt = (t - last) * 1e-8
            state[:, 0] *= np.exp(-dt / (1e11 * c))
            state[:, 1] *= np.exp(-dt / (on * d))
            if not checked and max(abs(state[:, 0])) > 0.04:
                np.testing.assert_allclose(state[:, 0], field("Cm", 3), atol=1e-10)
                np.testing.assert_allclose(state[:, 1], field("Cd", 3), atol=1e-10)
                checked = True
            state = np.einsum("ijk,ik->ij", maps, state)
            state[:, 0] += 1e-12 * x / (4096 * c)
            state[:, 1] *= np.exp(-40e-9 / (on * d))
            last = t + 8
        self.assertTrue(checked)
        n = sum(log["latched"] < t < log["read"] for t, _ in log["history"])
        held = state[:, 0] * np.exp(-(log["read"] - last - 8 * n) * 1e-8 / (1e11 * c))
        np.testing.assert_allclose(held, field("Vh"), atol=1e-9)
        # Backward Euler at 0.1 ns, resolved to the same 10 ns time bin.
        for k in range(4):
            out = f"o{k}"
            a, b, bias = parts[f"I{k}"]
            self.assertEqual((a, b), ("0", out))
            current = float(bias)
            for i in range(16):
                a, b, ctrl, gnd, g = parts[f"G{k}_{i}"]
                self.assertEqual({a, b}, {"0", out})
                self.assertEqual((ctrl, gnd), (f"h{i}", "0"))
                current += held[i] * float(g) * (1 if b == out else -1)
            self.assertAlmostEqual(current, log["current"][k], places=12)
            self.assertEqual(parts[f"R{k}"], [out, "0", "100k"])
            self.assertEqual(parts[f"C{k}"], [out, "0", "800p", "ic=0"])
            v = 0
            for j in range(1, 180001):
                v = (v + current * 1e-10 / 800e-12) / (1 + 1e-10 / (100000 * 800e-12))
                if v >= 0.02:
                    break
            self.assertEqual(round(j / 100), log["ticks"][k])
