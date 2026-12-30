"""Self-contained replay of a contiguous acquisition prefix."""

import hashlib, os, struct, time
from .signal_tape import COUNTS, HEAD, PROBES, FRAME, Hold, require, packet
from .live_spool import Spool

TAG = 32
CHUNK = 16 * FRAME + TAG


def anchor(session, s):
    require(isinstance(session, bytes) and len(session) == 16 and 0 <= s < len(COUNTS))
    return b"PI53" + session + bytes([s])


def seal(prev, index, data):
    return hashlib.sha256(prev + struct.pack("<I", index) + data).digest()


def header(s, probes, labels):
    require(len(probes) == PROBES and len(labels) == (512 if s < 2 else 0))
    return HEAD.pack(b"V053", s, COUNTS[s], len(labels)) + probes + labels


class Ledger:
    def __init__(self, f, session, s):
        self.f = f
        self.prev = anchor(session, s)
        self.seq = 0
        self.ns = []
        self.s = s
        require(f.tell() == 0 and f.seek(0, 2) == 0)

    def append(self, data, cut=None):
        a = time.perf_counter_ns()
        require(self.seq <= COUNTS[self.s] // 16)
        require(
            len(data)
            == (
                16 * FRAME
                if self.seq
                else HEAD.size + PROBES + (512 if self.s < 2 else 0)
            )
        )
        code = seal(self.prev, self.seq, data)
        block = data + code
        self.f.seek(0, 2)
        if cut is not None:
            cut(self.f, block)
        if self.f.write(block) != len(block):
            raise OSError("short write")
        self.f.flush()
        os.fsync(self.f.fileno())
        self.ns.append(time.perf_counter_ns() - a)
        self.prev = code
        self.seq += 1


def read_frame(f, s, i, start, saved):
    if not 0 <= i < saved:
        raise Hold("gap")
    f.seek(start + i * FRAME + (i // 16) * TAG)
    b = f.read(FRAME)
    require(len(b) == FRAME and b == packet(s, i, b[:128]))
    return b


class Prefix:
    def __init__(self, f, session, s):
        self.f, self.s = f, s
        prev = anchor(session, s)
        size = 512 if s < 2 else 0
        self.start = HEAD.size + PROBES + size + TAG
        f.seek(0)
        block = f.read(self.start)
        require(
            len(block) == self.start
            and block[: HEAD.size] == HEAD.pack(b"V053", s, COUNTS[s], size)
        )
        self.probes = block[HEAD.size : HEAD.size + PROBES]
        self.labels = block[HEAD.size + PROBES : -TAG]
        offsets = [
            struct.unpack_from("<Q", self.probes, i)[0] for i in range(0, PROBES, 264)
        ]
        require(
            offsets[0] == 0
            and offsets == sorted(set(offsets))
            and all(v % 64 == 0 and v < len(self) for v in offsets)
            and all(v < 4 for v in self.labels)
        )
        prev = seal(prev, 0, block[:-TAG])
        require(block[-TAG:] == prev)
        self.saved = self.tail = 0
        while self.saved < COUNTS[s]:
            data = f.read(CHUNK)
            if len(data) < CHUNK:
                self.tail = len(data)
                break
            prev = seal(prev, 1 + self.saved // 16, data[:-TAG])
            require(data[-TAG:] == prev)
            for k in range(16):
                b = data[k * FRAME : (k + 1) * FRAME]
                require(packet(s, self.saved + k, b[:128]) == b)
            self.saved += 16
        require(not f.read(1))
        self.last = prev.hex()

    def __len__(self):
        # Preserve the declared horizon. A short prefix is never an end-of-stream.
        return 64 * COUNTS[self.s]

    def fetch(self, i):
        return read_frame(self.f, self.s, i, self.start, self.saved)


class SealedSpool(Spool):
    def __init__(self, file, s, source, clock, capacity, session):
        self.ledger = Ledger(file, session, s)
        super().__init__(file, s, source, clock, capacity)
        self.start += TAG

    def write(self, data):
        require(not self.failed)
        try:
            self.ledger.append(data if self.ledger.seq else b"V053" + data[4:])
        except OSError as exc:
            self.failed = True
            raise Hold("recording write failed") from exc
        self.elapsed.append(self.ledger.ns[-1])
        self.digest.update(data)

    def fetch(self, i):
        require(not self.failed)
        try:
            return read_frame(self.f, self.s, i, self.start, self.saved)
        except (Hold, OSError) as exc:
            self.failed = True
            raise Hold("recording read failed") from exc
