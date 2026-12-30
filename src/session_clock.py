"""PI69. Relative input deadlines and output waits at durable boundaries."""

from .signal_tape import COUNTS, require

PERIOD = 32000


def fields(value):
    return value & 4095, (value >> 12) & 1023, value >> 22


def pack(cursor, count, events):
    require(0 <= cursor < 4096 and 0 <= events <= count <= max(COUNTS))
    return cursor | (count << 12) | (events << 22)


class Timeline:
    def __init__(self):
        self.times = [[] for _ in COUNTS]
        self.pauses = [set() for _ in COUNTS]

    def extend(self, s, count, ticks, horizon, pause):
        times = self.times[s]
        require(len(times) <= count <= horizon <= COUNTS[s])
        events = iter(ticks)
        e = next(events, None)
        last = times[-1] if times else 0
        for i in range(len(times), count):
            if e and e[0] == i:
                require(e[1] > last and e[1] != last + PERIOD)
                last = e[1]
                e = next(events, None)
            else:
                last += PERIOD
            require(last < 2**32)
            if i in self.pauses[s]:
                require(last > times[-1] + PERIOD)
            times.append(last)
        require(e is None)
        if pause:
            require(0 < count < COUNTS[s] and count not in self.pauses[s])
            self.pauses[s].add(count)

    def ready(self, first):
        return all(len(self.times[s]) == COUNTS[s] for s in range(first, 4))
