"""Job-scoped raw measurement log, owned by the virtual peripheral."""

import sqlite3, struct, zlib, time


class Observations:
    def __init__(self, path, identity, create=False, wal=False):
        if create:
            with path.open("xb"):
                pass
        self.db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
        self.ns = 0
        self.reused = 0
        self.fresh = 0
        self.changes = []
        try:
            self.db.execute("PRAGMA synchronous=FULL")
            if wal and create:
                self.db.execute("PRAGMA journal_mode=WAL")
            if wal and (
                self.db.execute("PRAGMA journal_mode").fetchone() != ("wal",)
                or self.db.execute("PRAGMA synchronous").fetchone() != (2,)
            ):
                raise ValueError("FULL WAL unavailable")
            if create:
                with self.db:
                    self.db.execute("CREATE TABLE meta(job TEXT PRIMARY KEY)")
                    self.db.execute("INSERT INTO meta VALUES(?)", (identity,))
                    self.db.execute(
                        "CREATE TABLE raw(stream INTEGER, sample INTEGER, value BLOB, crc INTEGER, PRIMARY KEY(stream,sample))"
                    )
                    self.db.execute(
                        "CREATE TABLE repeat(stream INTEGER, sample INTEGER, value BLOB, crc INTEGER)"
                    )
            if self.db.execute("SELECT job FROM meta").fetchall() != [(identity,)]:
                raise ValueError("wrong job")
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def read(self, s, k, values):
        before = time.perf_counter_ns()
        key = struct.pack("<2I", s, k)
        if len(values) != 20:
            raise ValueError("length")
        crc = zlib.crc32(key + values)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            found = self.db.execute(
                "SELECT value,crc FROM raw WHERE stream=? AND sample=?", (s, k)
            ).fetchone()
            if not found:
                self.db.execute("INSERT INTO raw VALUES(?,?,?,?)", (s, k, values, crc))
                answer = values
                self.fresh += 1
            else:
                answer, saved = found
                if len(answer) != 20 or zlib.crc32(key + answer) != saved:
                    raise ValueError("damaged observation")
                self.db.execute(
                    "INSERT INTO repeat VALUES(?,?,?,?)", (s, k, values, crc)
                )
                self.reused += 1
                if values != answer:
                    self.changes.append(
                        [
                            s,
                            k,
                            list(struct.unpack("<5i", answer)),
                            list(struct.unpack("<5i", values)),
                        ]
                    )
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        finally:
            self.ns += time.perf_counter_ns() - before
        if answer[:4] != values[:4]:
            raise ValueError("changed winner")
        return answer
