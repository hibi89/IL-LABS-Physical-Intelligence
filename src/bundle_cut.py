"""PD58. Tear one real mixed record and replay only the durable prefix."""

import io, os, sys, subprocess, tempfile
from pathlib import Path
from .bundle import DATA, ROW, HDR, FRAME, TAG, Replay, File, scan, require, Hold
from .signal_tape import COUNTS


def worker(src, dest, session, cut, mode):
    with src.open("rb") as f, dest.open("xb", buffering=0) as g:
        file = File(g, session)
        for start, body in scan(f, session):
            if start == cut:
                if mode == "after":
                    file.append(body)
                    os._exit(74)
                n = HDR.size + 16 * FRAME + 17 if mode == "row" else len(body)
                require(g.write(body[:n]) == n)
                os._exit(73)
            file.append(body)
        raise ValueError("no mixed record")


class Window:
    def __init__(self, out):
        self.out = out
        self.saved = out.saved[2]

    def __len__(self):
        return COUNTS[2] * 64

    def fetch(self, i):
        return self.out.fetch(2, i)


class WinnerChanged(Hold):
    def __init__(self, s, k, old, new):
        self.detail = [
            s,
            k,
            int.from_bytes(old[:4], "little"),
            int.from_bytes(new[:4], "little"),
        ]
        super().__init__("changed winner")


class Readback:
    def __init__(self, out):
        self.out = out
        self.rows = []
        self.reused = 0
        self.changed = []

    def position(self):
        return self.out.pos

    def stage(self, s, row):
        self.rows.append((s, row[0]))

    def read(self, s, k, v):
        if (s, k) not in self.out.raw:
            return v
        old = self.out.raw[s, k]
        if old[:4] != v[:4]:
            raise WinnerChanged(s, k, old, v)
        self.reused += 1
        if v != old:
            self.changed.append([s, k])
        return old


def restart(out, fw, media, model, *, diagnose=False, device_cls=None):
    from .gap_arm import Gap

    empty = (None, b"", b"")
    streams = [empty, empty, (Window(out), *out.meta[2]), empty]
    log = Readback(out)
    d = (device_cls or Gap)(fw, streams, media, log, [0], 4)
    d.limit = 10000
    r = d.measure()
    if diagnose:
        issues = dict(
            end=r["end"],
            error=r["error"],
            same_media=d.store() == media,
            same_model=d.learner() == model,
            match=all(d.rows.get(k) == v for k, v in out.rows.items()),
            reused=log.reused,
            observed=len(out.raw),
        )
        if not (
            r["end"][0] == 5
            and r["end"][-1] == 31
            and (r["error"] or [])[:2] == [2, out.saved[2]]
            and all(issues[k] for k in ("same_media", "same_model", "match"))
            and log.reused == len(out.raw)
        ):
            return dict(hold="restart_rejected", **issues)
    require(
        r["end"][0] == 5
        and r["end"][-1] == 31
        and r["error"][:2] == [2, out.saved[2]]
        and d.store() == media
        and d.learner() == model
    )
    require(
        all(d.rows.get(key) == v for key, v in out.rows.items())
        and log.reused == len(out.raw)
    )
    return dict(
        end=r["end"],
        error=r["error"],
        confirmed=len(out.rows),
        observed=len(out.raw),
        reused=log.reused,
        changed=log.changed,
        unpublished=len(d.rows) - len(out.rows),
    )


def same(r, ref):
    require(
        r.saved == ref.saved
        and r.rows == ref.rows
        and r.raw == ref.raw
        and r.pos == ref.pos
        and r.meta == ref.meta
    )


def exercise(folder, name, session, fw, base):
    path = folder / (name + ".pi")
    data = path.read_bytes()
    cuts = [
        (offset, b)
        for offset, b in scan(io.BytesIO(data), session)
        if HDR.unpack_from(b)[1] == DATA
    ]
    at, body = cuts[11]
    _, _, s, n, a, b, _ = HDR.unpack_from(body)
    require(s == 2 and n == 16 and a and (b or name == "direct"))
    length = len(body) + TAG
    before = Replay(io.BytesIO(data[:at]), session)
    after = Replay(io.BytesIO(data[: at + length]), session)
    require(
        before.saved[2] == 176
        and after.saved[2] == 192
        and len(after.rows) == len(before.rows) + a
        and len(after.raw) == len(before.raw) + b
    )
    for i in range(length + 1):
        out = Replay(io.BytesIO(data[: at + i]), session)
        same(out, before if i < length else after)
        require(out.tail == i % length)
    for i in (HDR.size, HDR.size + n * FRAME, length - 1):
        bad = bytearray(data[: at + length])
        bad[at + i] ^= 1
        try:
            Replay(io.BytesIO(bad), session)
            raise AssertionError("corrupt record accepted")
        except Hold:
            pass
    cases = {}
    for mode in ("row", "tag", "after"):
        dest = folder / (name + "-" + mode)
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "src.bundle_cut",
                "--worker",
                str(path),
                str(dest),
                session.hex(),
                str(at),
                mode,
            ],
            timeout=60,
        )
        require(proc.returncode == (74 if mode == "after" else 73))
        with dest.open("rb") as f:
            out = Replay(f, session)
            same(out, after if mode == "after" else before)
            require(dest.read_bytes() == data[: dest.stat().st_size])
            cases[mode] = dict(
                saved=out.saved[2],
                tail=out.tail,
                **restart(out, fw, base.checkpoint, base.learner())
            )
            print(name, mode, cases[mode], flush=True)
    return dict(lengths=length + 1, rows=a, observations=b, corrupt=3, cases=cases)


def study(build):
    from .bundle_arm import setup, schedules, run, SESSION, layout

    result = {}
    with tempfile.TemporaryDirectory(dir="..") as tmp:
        folder = Path(tmp)
        _, sources, base, truth = setup(build, folder)
        for name, image in (("cell", "pd50.elf"), ("direct", "pd50-direct.elf")):
            run(folder, build, sources, base, truth, name, *schedules())
            result[name] = exercise(folder, name, SESSION, layout(build / image), base)
    return result, {}


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        src, dest, key, start, mode = sys.argv[2:]
        worker(Path(src), Path(dest), bytes.fromhex(key), int(start), mode)
    else:
        from .group_arm import main

        main(study)
