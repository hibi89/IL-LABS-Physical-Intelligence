"""Bounded sensor backlog with an independent, serial, trace-clocked sink."""

import hashlib, os, time
from collections import deque
from .signal_tape import HEAD, FRAME, COUNTS, packet, Hold, require

PERIOD = 32000


class Spool:
    def __init__(self, file, s, source, clock, capacity):
        raw, probes, labels = source
        self.s = s
        self.source = iter(
            memoryview(raw).cast("B")[i : i + 128] for i in range(0, len(raw) * 2, 128)
        )
        self.f = file
        self.capacity = capacity
        self.arrived = self.saved = self.peak = 0
        self.q = deque()
        self.ends = deque()
        self.elapsed = []
        self.digest = hashlib.sha256()
        self.header = (clock["header"] + 9) // 10
        self.start = HEAD.size + len(probes) + len(labels)
        self.write(HEAD.pack(b"V049", s, COUNTS[s], len(labels)) + probes + labels)
        self.end = 0
        self.durations = iter(clock["groups"])
        require(len(raw) == len(self) and capacity > 0)

    def __len__(self):
        return 64 * COUNTS[self.s]

    def write(self, data):
        start = time.perf_counter_ns()
        self.f.seek(0, 2)
        require(self.f.write(data) == len(data))
        self.f.flush()
        os.fsync(self.f.fileno())
        self.elapsed.append(time.perf_counter_ns() - start)
        self.digest.update(data)

    def drain(self, at):
        while self.ends and self.ends[0] <= at:
            self.write(b"".join(self.q.popleft() for _ in range(16)))
            self.saved += 16
            self.ends.popleft()

    def advance(self, at):
        while self.arrived < COUNTS[self.s] and (self.arrived + 1) * PERIOD <= at:
            now = (self.arrived + 1) * PERIOD
            self.drain(now)
            if len(self.q) >= self.capacity:
                raise Hold("full")
            self.q.append(packet(self.s, self.arrived, bytes(next(self.source))))
            self.arrived += 1
            self.peak = max(self.peak, len(self.q))
            if self.arrived % 16 == 0:
                count, ns = next(self.durations)
                require(count == 16)
                self.end = max(now, self.end) + (ns + 9) // 10
                self.ends.append(self.end)
        self.drain(at)

    def fetch(self, i):
        if i < 0 or i >= self.saved:
            raise Hold("late")
        self.f.seek(self.start + i * FRAME)
        b = self.f.read(FRAME)
        require(len(b) == FRAME and packet(self.s, i, b[:128]) == b)
        return b
