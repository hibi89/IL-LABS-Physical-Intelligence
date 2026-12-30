"""Durable input and output groups for the virtual station."""

import sqlite3, struct, time, zlib
from .measurement_log import Observations


def crc(s, k, data):
    return zlib.crc32(struct.pack("<2I", s, k) + data)


class Groups(Observations):
    def __init__(self, path, job, create=False):
        super().__init__(path, job, create, True)
        if create:
            with self.db:
                self.db.execute(
                    "CREATE TABLE decisions(stream INTEGER, sample INTEGER, data BLOB, crc INTEGER, PRIMARY KEY(stream,sample))"
                )
                self.db.execute(
                    "CREATE TABLE boundary(id INTEGER PRIMARY KEY, pos INTEGER)"
                )
                self.db.execute("INSERT INTO boundary VALUES(1,0)")
        self.times = []
        self.rows = []
        self.raw = []
        self.pending = {}
        self.duplicates = 0

    def read(self, s, k, data):
        if len(data) != 20:
            raise ValueError("bad observation")
        saved = self.db.execute(
            "SELECT value,crc FROM raw WHERE stream=? AND sample=?", (s, k)
        ).fetchone()
        if saved is None:
            if (s, k) in self.pending:
                raise ValueError("pending duplicate")
            self.pending[s, k] = data
            answer = data
        else:
            answer, checksum = saved
            if crc(s, k, answer) != checksum:
                raise ValueError("damaged observation")
            if answer[:4] != data[:4]:
                raise ValueError("changed winner")
            if answer != data:
                self.changes.append([s, k])
            self.reused += 1
        self.raw.append((saved is not None, s, k, data, crc(s, k, data)))
        return answer

    def stage(self, s, row):
        data = struct.pack("<3I9i", *row)
        self.rows.append((s, row[0], data, crc(s, row[0], data)))

    def position(self):
        return self.db.execute("SELECT pos FROM boundary WHERE id=1").fetchone()[0]

    def commit(self, pos=None):
        if pos is None and not (self.rows or self.raw):
            return
        start = time.perf_counter_ns()
        duplicates = 0
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for repeat, s, k, data, c in self.raw:
                table = "repeat" if repeat else "raw"
                self.db.execute(f"INSERT INTO {table} VALUES(?,?,?,?)", (s, k, data, c))
            for s, k, data, c in self.rows:
                found = self.db.execute(
                    "SELECT data,crc FROM decisions WHERE stream=? AND sample=?", (s, k)
                ).fetchone()
                if found is None:
                    self.db.execute(
                        "INSERT INTO decisions VALUES(?,?,?,?)", (s, k, data, c)
                    )
                elif found != (data, c):
                    raise ValueError("conflicting delivery")
                else:
                    duplicates += 1
            if pos is not None:
                self.db.execute("UPDATE boundary SET pos=max(pos,?) WHERE id=1", (pos,))
        self.times.append(time.perf_counter_ns() - start)
        self.duplicates += duplicates
        self.raw.clear()
        self.rows.clear()
        self.pending.clear()

    def published(self):
        result = {}
        for s, k, b, c in self.db.execute("SELECT * FROM decisions"):
            if crc(s, k, b) != c:
                raise ValueError("damaged decision")
            result[s, k] = list(struct.unpack("<3I9i", b))
        return result
