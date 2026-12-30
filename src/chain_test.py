"""PD53. Verify recorder cuts independently of the emulated sensor."""

import io, os, subprocess, sys, tempfile, time
from pathlib import Path
from .chain_tape import Ledger, Prefix, header, CHUNK, TAG, FRAME, Hold, packet, COUNTS
from .signal_tape import backlog

SESSION = bytes.fromhex("53000000000000000000000000000001")


def encode(path, s, src, phase=None):
    raw, probes, labels = src
    with path.open("xb", buffering=0) as f:
        ledger = Ledger(f, SESSION, s)
        ledger.append(header(s, probes, labels))
        ns = []
        for i in range(0, COUNTS[s], 16):
            a = time.perf_counter_ns()
            payload = b"".join(
                packet(s, j, raw[128 * j : 128 * (j + 1)]) for j in range(i, i + 16)
            )

            def interrupt(file, data):
                if phase in ("body", "tag"):
                    n = 913 if phase == "body" else CHUNK - 7
                    if file.write(data[:n]) == n:
                        os._exit(71)
                    raise OSError("short test injection")

            ledger.append(payload, interrupt if i == 224 else None)
            if phase == "after" and i == 224:
                os._exit(72)
            ns.append([16, time.perf_counter_ns() - a])
        return dict(header=ledger.ns[0], groups=ns, **backlog(ns))


def study(build):
    from .group_arm import material, inputs, check

    results = []
    times = []
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        root = Path(tmp)
        src = root / "signals"
        material(src)
        streams = inputs(src, (1, b"sensor"))[0]
        for s, fields in enumerate(streams):
            path = root / f"{s}.rec"
            raw, p, l = map(bytes, fields)
            t = encode(path, s, (raw, p, l))
            times.append(t)
            with path.open("rb") as f:
                r = Prefix(f, SESSION, s)
                check(
                    r.saved == COUNTS[s]
                    and not r.tail
                    and r.probes == p
                    and r.labels == l
                )
                check(
                    all(
                        r.fetch(i)[:128] == raw[128 * i : 128 * (i + 1)]
                        for i in range(r.saved)
                    )
                )
                results.append([r.saved, path.stat().st_size, r.last])
            print(s, r.saved, t["peak"], flush=True)
        data = (root / "2.rec").read_bytes()
        for n in range(CHUNK + 1):
            r = Prefix(io.BytesIO(data[: len(data) - CHUNK + n]), SESSION, 2)
            check(r.saved == (384 if n == CHUNK else 368) and r.tail == n % CHUNK)
        damaged = []
        for fault, index in (
            ("header", 16),
            ("body", 900),
            ("tag", -1),
            ("order", 0),
            ("session", 0),
            ("extra", 0),
        ):
            b = bytearray(data)
            key = SESSION
            if index:
                b[index] ^= 1
            elif fault == "order":
                b[-2 * CHUNK :] = b[-CHUNK:] + b[-2 * CHUNK : -CHUNK]
            elif fault == "session":
                key = bytes(16)
            else:
                b.append(0)
            try:
                Prefix(io.BytesIO(b), key, 2)
                raise AssertionError(fault)
            except Hold:
                damaged.append(fault)
        cuts = {}
        for mode, count, tail in (
            ("body", 224, 913),
            ("tag", 224, CHUNK - 7),
            ("after", 240, 0),
        ):
            dest = root / mode
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.chain_test",
                    "--worker",
                    str(src),
                    str(dest),
                    mode,
                ],
                timeout=60,
            )
            check(proc.returncode == (72 if mode == "after" else 71))
            with dest.open("rb") as f:
                r = Prefix(f, SESSION, 2)
                check((r.saved, r.tail) == (count, tail))
                check(dest.read_bytes() == data[: dest.stat().st_size])
                try:
                    r.fetch(r.saved)
                    raise AssertionError("crossed gap")
                except Hold:
                    cuts[mode] = [r.saved, r.tail, proc.returncode]
        print(cuts, flush=True)
    return dict(files=results, lengths=CHUNK + 1, rejected=damaged, cuts=cuts), dict(
        streams=times
    )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        src, dest, phase = sys.argv[2:]
        encode(
            Path(dest),
            2,
            (
                (Path(src) / "pair.q12").read_bytes(),
                (Path(src) / "pair.probes").read_bytes(),
                b"",
            ),
            phase,
        )
    else:
        from .group_arm import main

        main(study)
