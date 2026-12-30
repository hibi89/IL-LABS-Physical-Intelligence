"""Local idempotent event receiver. Transaction ownership stays with the caller."""

import json


def initialize(db):
    db.execute("PRAGMA synchronous=FULL")
    db.execute(
        "CREATE TABLE IF NOT EXISTS events(stream INTEGER, start INTEGER, data TEXT NOT NULL, PRIMARY KEY(stream,start))"
    )
    db.commit()


def deliver(db, stream, row):
    key = (stream, row[0])
    payload = json.dumps(row, separators=(",", ":"), allow_nan=False)
    db.execute("BEGIN IMMEDIATE")
    found = db.execute(
        "SELECT data FROM events WHERE stream=? AND start=?", key
    ).fetchone()
    if found is not None:
        if found[0] != payload:
            db.rollback()
            raise ValueError("conflicting delivery")
        return False
    db.execute("INSERT INTO events VALUES(?,?,?)", (*key, payload))
    return True
