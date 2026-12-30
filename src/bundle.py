"""Single append-only log of sensor blocks, observations and decisions."""

import hashlib, os, struct, time
from .session_clock import fields, Timeline
from .signal_tape import COUNTS, FRAME, PROBES, packet, require, Hold

HDR = struct.Struct("<4sBBHHHI")
ROW = struct.Struct("<3I9i")
RAW = struct.Struct("<I20s")
BEGIN, META, DATA, OUTPUT, BARRIER = range(5)
TIMED = 5
TICK = struct.Struct("<II")
WAIT = struct.Struct("<I")
TAG = 32


def root(session):
    require(len(session) == 16)
    return b"PI57" + session


def size(h):
    magic, kind, s, n, a, b, pos = HDR.unpack(h)
    if magic in (b"PI69", b"PI70", b"PI75"):
        cursor, count, events = fields(pos)
        require(s < 4 and kind <= BARRIER and events <= count <= COUNTS[s])
        require(kind not in (BEGIN, META) or count == 0)
        return (
            size(HDR.pack(b"PI57", kind, s, n, a, b, cursor))
            + events * TICK.size
            + (
                WAIT.size
                if (magic == b"PI70" and kind == BARRIER) or magic == b"PI75"
                else 0
            )
        )
    require(
        magic == b"PI57"
        and s < 4
        and kind <= TIMED
        and n == (16 if kind in (DATA, TIMED) else 0)
    )
    require(a * ROW.size + b * RAW.size <= 16384)
    require(kind not in (BEGIN, META) or not (a or b))
    require(kind in (BEGIN, BARRIER, TIMED) or pos == 0)
    if kind == TIMED:
        require(s == 2 and pos >> 16 <= (pos & 65535) <= COUNTS[s])
    return (
        n * FRAME
        + (TICK.size * (pos >> 16) if kind == TIMED else 0)
        + a * ROW.size
        + b * RAW.size
        + (PROBES + (512 if s < 2 else 0) if kind == META else 0)
    )


def record(kind, s, data=b"", rows=(), raw=(), pos=0):
    h = HDR.pack(b"PI57", kind, s, 16 if kind == DATA else 0, len(rows), len(raw), pos)
    body = data + b"".join(rows) + b"".join(raw)
    require(len(body) == size(h))
    return h + body


def split(body):
    _, kind, s, _, a, b, _ = HDR.unpack_from(body)
    if kind != DATA or not (a or b):
        return [body]
    offset = HDR.size + 16 * FRAME
    return [
        record(DATA, s, body[HDR.size : offset]),
        HDR.pack(b"PI57", OUTPUT, s, 0, a, b, 0) + body[offset:],
    ]


class File:
    def __init__(self, f, session):
        require(f.seek(0, 2) == 0)
        self.f = f
        self.prev = root(session)
        self.times = []
        self.failed = False

    def append(self, body):
        require(not self.failed)
        start = time.perf_counter_ns()
        code = hashlib.sha256(self.prev + body).digest()
        blob = body + code
        self.failed = True
        p = self.f.seek(0, 2)
        require(self.f.write(blob) == len(blob))
        self.f.flush()
        os.fsync(self.f.fileno())
        self.prev = code
        self.times.append(time.perf_counter_ns() - start)
        self.failed = False
        return p + HDR.size


def scan(f, session):
    f.seek(0)
    prev = root(session)
    while True:
        start = f.tell()
        h = f.read(HDR.size)
        if len(h) < HDR.size:
            return
        n = size(h)
        data = f.read(n + TAG)
        if len(data) < n + TAG:
            return
        body = h + data[:n]
        prev = hashlib.sha256(prev + body).digest()
        require(data[n:] == prev)
        yield start, body


def fetch(f, offsets, s, i):
    if i < 0 or i // 16 >= len(offsets):
        raise Hold("gap")
    f.seek(offsets[i // 16] + i % 16 * FRAME)
    b = f.read(FRAME)
    require(len(b) == FRAME and packet(s, i, b[:128]) == b)
    return b


class Replay:
    def __init__(self, f, session):
        self.f = f
        self.boundaries = []
        self.receipts = []
        self.version = None
        self.clock = Timeline()
        self.deadlines = []
        self.timed = None
        self.rows = {}
        self.raw = {}
        self.meta = {}
        self.offsets = [[] for _ in COUNTS]
        self.pos = None
        self.end = self.count = self.mixed = 0
        current = None
        for at, body in scan(f, session):
            magic, kind, s, n, a, b, pos = HDR.unpack_from(body)
            if self.version is None:
                self.version = magic
            require(magic == self.version)
            data = body[HDR.size :]
            if magic in (b"PI69", b"PI70", b"PI75"):
                pos, count, events = fields(pos)
                if magic == b"PI75":
                    elapsed = WAIT.unpack(data[-WAIT.size :])[0]
                    require((kind == BEGIN) == (elapsed == 0))
                    self.receipts.append((kind, s, elapsed))
                    data = data[: -WAIT.size]
                if magic == b"PI70" and kind == BARRIER:
                    self.boundaries.append([pos, WAIT.unpack(data[-WAIT.size :])[0]])
                    data = data[: -WAIT.size]
                offset = len(data) - events * TICK.size
                self.clock.extend(
                    s,
                    count,
                    TICK.iter_unpack(data[offset:]),
                    len(self.offsets[s]) * 16,
                    kind == OUTPUT,
                )
                data = data[:offset]
                if kind == BARRIER and current is not None:
                    require(count == COUNTS[s])
            if kind == BEGIN:
                require(self.pos is None and (s, pos) in ((0, 0), (2, 1559)))
                self.first = s
                self.pos = pos
            else:
                require(self.pos is not None)
                if kind == META:
                    require(s == self.first + len(self.meta))
                    if current is not None:
                        require(len(self.offsets[current]) * 16 == COUNTS[current])
                    self.meta[s] = (data[:PROBES], data[PROBES:])
                    current = s
                    data = b""
                elif kind == BARRIER:
                    require(
                        pos >= self.pos
                        and s == (current if current is not None else self.first)
                    )
                    require(current is None or len(self.offsets[s]) * 16 == COUNTS[s])
                    self.pos = pos
                else:
                    require(s == current)
                horizon = 16 * len(self.offsets[s])
                if n and s == 2:
                    if self.timed is None:
                        self.timed = kind == TIMED
                    require(self.timed == (kind == TIMED))
                    if self.timed:
                        self.timeline(data, pos, horizon)
                        data = data[: len(data) - TICK.size * (pos >> 16)]
                if n:
                    require(horizon + n <= COUNTS[s])
                    for j in range(n):
                        v = data[j * FRAME : (j + 1) * FRAME]
                        require(packet(s, horizon + j, v[:128]) == v)
                    self.offsets[s].append(at + HDR.size)
                    data = data[n * FRAME :]
                    self.mixed += int(bool(a or b))
                for row in ROW.iter_unpack(data[: a * ROW.size]):
                    key = s, row[0]
                    require(key not in self.rows and row[0] < 64 * horizon)
                    self.rows[key] = list(row)
                for k, v in RAW.iter_unpack(data[a * ROW.size :]):
                    require((s, k) not in self.raw and k <= 64 * horizon)
                    self.raw[s, k] = v
            self.end = at + len(body) + TAG
            self.count += 1
        require(self.pos is not None)
        self.tail = f.seek(0, 2) - self.end
        self.saved = [len(x) * 16 for x in self.offsets]

    def timeline(self, data, pos, horizon):
        count = pos & 65535
        start = len(self.deadlines)
        require(start <= count <= horizon)
        ticks = iter(TICK.iter_unpack(data[len(data) - TICK.size * (pos >> 16) :]))
        item = next(ticks, None)
        t = self.deadlines[-1] if start else 0
        for i in range(start, count):
            if item and item[0] == i:
                require(item[1] > t and item[1] != t + 32000)
                t = item[1]
                item = next(ticks, None)
            else:
                t += 32000
            self.deadlines.append(t)
        require(item is None)

    def fetch(self, s, i):
        return fetch(self.f, self.offsets[s], s, i)

    @property
    def complete(self):
        return (
            not self.tail
            and (
                self.version not in (b"PI69", b"PI70", b"PI75")
                or self.clock.ready(self.first)
            )
            and self.pos == 2059
            and self.saved[self.first :] == list(COUNTS[self.first :])
        )
