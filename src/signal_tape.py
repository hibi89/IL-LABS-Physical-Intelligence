"""Fixed PD49 acquisition profile. External logger, immutable after sealing."""

import hashlib, os, struct, time, zlib
from contextlib import ExitStack
from collections import deque

COUNTS = (384, 384, 384, 96)
HEAD = struct.Struct("<4sIII")
FRAME = 132
PROBES = 792


class Hold(ValueError):
    pass


def require(ok):
    if not ok:
        raise Hold("unavailable or invalid input")


def packet(s, i, raw):
    require(len(raw) == 128)
    return raw + struct.pack("<I", zlib.crc32(struct.pack("<II", s, i) + raw))


def store(path, s, stream, batch):
    raw, probes, labels = stream
    require(
        batch in (1, 16, 64)
        and len(raw) == 64 * COUNTS[s]
        and len(probes) == PROBES
        and len(labels) == (512 if s < 2 else 0)
    )
    times = []
    digest = hashlib.sha256()

    def send(data):
        require(f.write(data) == len(data))
        digest.update(data)
        f.flush()
        os.fsync(f.fileno())

    with path.open("xb") as f:
        start = time.perf_counter_ns()
        send(HEAD.pack(b"V049", s, COUNTS[s], len(labels)) + probes + labels)
        header = time.perf_counter_ns() - start
        for a in range(0, COUNTS[s], batch):
            start = time.perf_counter_ns()
            b = min(COUNTS[s], a + batch)
            data = b"".join(
                packet(s, i, bytes(raw[64 * i : 64 * i + 64])) for i in range(a, b)
            )
            send(data)
            times.append([b - a, time.perf_counter_ns() - start])
    return digest.hexdigest(), dict(header=header, groups=times)


def backlog(groups, period=320000):
    pending = deque()
    at = done = peak = 0
    for count, ns in groups:
        for _ in range(count):
            at += period
            while pending and pending[0][0] <= at:
                pending.popleft()
            peak = max(peak, sum(n for _, n in pending) + _ + 1)
        done = max(done, at) + ns
        pending.append((done, count))
    return dict(peak=peak, tail_ns=done - at)


class Frames:
    def __init__(self, f, s, expected):
        self.f, self.s = f, s
        self.reads = self.ns = 0
        size = 512 if s < 2 else 0
        header = f.read(HEAD.size + PROBES + size)
        require(
            len(header) == HEAD.size + PROBES + size
            and HEAD.unpack_from(header) == (b"V049", s, COUNTS[s], size)
        )
        self.probes = header[HEAD.size : HEAD.size + PROBES]
        self.labels = header[HEAD.size + PROBES :]
        offsets = [
            struct.unpack_from("<Q", self.probes, i)[0] for i in range(0, PROBES, 264)
        ]
        require(
            offsets[0] == 0
            and offsets == sorted(set(offsets))
            and all(v % 64 == 0 and v < len(self) for v in offsets)
            and all(v < 4 for v in self.labels)
        )
        self.start = len(header)
        h = hashlib.sha256(header)
        for i in range(COUNTS[s]):
            h.update(self.fetch(i))
        require(f.read(1) == b"" and h.hexdigest() == expected)

    def fetch(self, i):
        self.f.seek(self.start + i * FRAME)
        data = self.f.read(FRAME)
        require(len(data) == FRAME and data == packet(self.s, i, data[:128]))
        return data

    def __len__(self):
        return 64 * COUNTS[self.s]

    def __getitem__(self, k):
        require(
            isinstance(k, slice)
            and k.step is None
            and 0 <= k.start < k.stop <= len(self)
            and k.start % 64 == 0
            and k.stop - k.start == 64
        )
        start = time.perf_counter_ns()
        data = self.fetch(k.start // 64)
        self.ns += time.perf_counter_ns() - start
        self.reads += 1
        return memoryview(data)[:128]


class Recording(ExitStack):
    def __init__(self, folder, keys):
        super().__init__()
        self.streams = []
        start = time.perf_counter_ns()
        try:
            require(len(keys) == len(COUNTS))
            for s, key in enumerate(keys):
                f = self.enter_context((folder / f"{s}.rec").open("rb", buffering=0))
                raw = Frames(f, s, key)
                self.streams.append((raw, raw.probes, raw.labels))
            self.preflight = time.perf_counter_ns() - start
        except OSError as e:
            self.close()
            raise Hold("missing recording") from e
        except BaseException:
            self.close()
            raise
