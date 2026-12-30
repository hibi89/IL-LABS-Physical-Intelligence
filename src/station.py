"""File-backed local instrument. Each run pins its model and source."""

import argparse, hashlib, json, sqlite3
from pathlib import Path
import numpy as np
from .live import initial, feed, learn, validate


def open_db(path):
    db = sqlite3.connect(path)
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS members(version INTEGER,name TEXT,start INTEGER,PRIMARY KEY(version,name,start));
    CREATE TABLE IF NOT EXISTS models(id INTEGER PRIMARY KEY,weights TEXT);
    INSERT OR IGNORE INTO models VALUES(0,'null');
    CREATE TABLE IF NOT EXISTS active(singleton INTEGER PRIMARY KEY,version INTEGER);
    INSERT OR IGNORE INTO active VALUES(1,0);
    CREATE TABLE IF NOT EXISTS runs(name TEXT PRIMARY KEY,digest TEXT,version INTEGER,state TEXT,done INTEGER);
    CREATE TABLE IF NOT EXISTS rows(name TEXT,start INTEGER,payload TEXT,PRIMARY KEY(name,start));
    CREATE TABLE IF NOT EXISTS labels(name TEXT,start INTEGER,label INTEGER,role TEXT,PRIMARY KEY(name,start));
    """)
    return db


def version(db):
    return db.execute("SELECT version FROM active WHERE singleton=1").fetchone()[0]


def restore(db, v):
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM models WHERE id=?", (v,)).fetchone():
            raise ValueError("unknown model")
        db.execute("UPDATE active SET version=?", (v,))


def ingest(
    db,
    name,
    path,
    limit=None,
    adaptive=False,
    calibration=None,
    profiles=None,
    probe_log=None,
):
    token = None
    if probe_log is not None:
        if not adaptive or profiles is not None or calibration is not None:
            raise ValueError("probe log requires adaptive only")
        from .transition import replay, flag
        from .calibration import guard

        log = probe_log.read_bytes()
        token = "probe-v1-" + hashlib.sha256(log).hexdigest()
    if profiles is not None:
        if not adaptive or calibration is not None:
            raise ValueError("profiles requires adaptive only")
        from .profiles import parse, select, quarantine
        from .calibration import guard

        token, bank = parse(profiles.read_bytes())
    if calibration is not None:
        if not adaptive:
            raise ValueError("calibration requires adaptive")
        from .calibration import reference, correct, guard

        token, coeff = reference(calibration.read_bytes())
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if not raw or len(raw) % 2:
        raise ValueError("expected signed little-endian int16")
    x = np.frombuffer(raw, dtype="<i2")
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "INSERT OR IGNORE INTO runs VALUES(?,?,?,?,0)",
            (
                name,
                digest,
                version(db),
                json.dumps(dict(initial(), adaptive=adaptive, calibration=token)),
            ),
        )
        old, v, state, done = db.execute(
            "SELECT digest,version,state,done FROM runs WHERE name=?", (name,)
        ).fetchone()
        if old != digest:
            raise ValueError("input changed")
        if json.loads(state).get("adaptive", False) != adaptive:
            raise ValueError("engine changed")
        if json.loads(state).get("calibration") != token:
            raise ValueError("reference changed")
        if done:
            return
        w = json.loads(
            db.execute("SELECT weights FROM models WHERE id=?", (v,)).fetchone()[0]
        )
        s = json.loads(state)
        end = len(x) if limit is None else min(len(x), s["n"] + limit)
        if end <= s["n"]:
            raise ValueError("limit")
        values = x[s["n"] : end].tolist()
        if probe_log is not None:
            recent, s["transitions"] = replay(x.tolist(), log)
            origin = 0
            values = recent[s["n"] : end]
        elif profiles is not None:
            recent, s["profiles"] = select(x.tolist(), bank)
            origin = 0
            values = recent[s["n"] : end]
        elif token:
            values, recent, origin = correct(s, values, coeff)
            s["coeff"] = coeff
        if adaptive and v:
            from .overlap import fast

            rows = fast(s, values, w, end == len(x))
        else:
            rows = feed(
                s, values, "hybrid" if v else "capture", w, finish=end == len(x)
            )
        if adaptive:
            from .overlap import recover

            if token:
                recover(rows, recent, origin)
                guard(rows, recent, origin)
                if profiles is not None:
                    quarantine(rows, s["profiles"])
                if probe_log is not None:
                    flag(rows, s["transitions"])
            else:
                recover(rows, x[:end])
        db.executemany(
            "INSERT INTO rows VALUES(?,?,?)",
            [(name, r["start"], json.dumps(r, allow_nan=False)) for r in rows],
        )
        db.execute(
            "UPDATE runs SET state=?,done=? WHERE name=?",
            (json.dumps(s, allow_nan=False), end == len(x), name),
        )


def results(db, name):
    return [
        json.loads(row[0])
        for row in db.execute(
            "SELECT payload FROM rows WHERE name=? ORDER BY start", (name,)
        )
    ]


def train(db, fit_name, check_name, fit_labels, check_labels):
    with db:
        db.execute("BEGIN IMMEDIATE")
        all_data = []
        sources = set()
        for name, labels, role in [
            (fit_name, fit_labels, "fit"),
            (check_name, check_labels, "check"),
        ]:
            info = db.execute(
                "SELECT digest,done FROM runs WHERE name=?", (name,)
            ).fetchone()
            if not info or not info[1] or info[0] in sources:
                raise ValueError("independent complete streams required")
            sources.add(info[0])
            known = db.execute(
                "SELECT DISTINCT role FROM labels JOIN runs USING(name) WHERE digest=?",
                (info[0],),
            ).fetchall()
            if any(t[0] != role for t in known):
                raise ValueError("split changed")
            rows = {str(r["start"]): r for r in results(db, name) if "memory" in r}
            if not labels or any(
                k not in rows or type(y) != int or y not in range(4)
                for k, y in labels.items()
            ):
                raise ValueError("invalid label")
            if set(labels.values()) != set(range(4)):
                raise ValueError("four classes required")
            for k, y in labels.items():
                previous = db.execute(
                    "SELECT label FROM labels JOIN runs USING(name) WHERE digest=? AND start=?",
                    (info[0], int(k)),
                ).fetchall()
                if any(t[0] != y for t in previous):
                    raise ValueError("label conflict")
                db.execute(
                    "INSERT OR IGNORE INTO labels VALUES(?,?,?,?)",
                    (name, int(k), y, role),
                )
            all_data.append([(rows[k], y) for k, y in labels.items()])
        parent = version(db)
        inherited = db.execute(
            "SELECT name,start FROM members WHERE version=?", (parent,)
        ).fetchall()
        if parent and not inherited:
            raise ValueError("missing training lineage")
        members = set(inherited) | {(fit_name, int(k)) for k in fit_labels}
        db.execute(
            "CREATE TEMP TABLE IF NOT EXISTS selected(name TEXT,start INTEGER,PRIMARY KEY(name,start))"
        )
        db.execute("DELETE FROM selected")
        db.executemany("INSERT INTO selected VALUES(?,?)", sorted(members))
        prior = [
            (json.loads(p), y)
            for p, y in db.execute(
                "SELECT payload,label FROM selected JOIN rows USING(name,start) JOIN labels USING(name,start) JOIN runs USING(name) WHERE role='fit' GROUP BY digest,start ORDER BY digest,start"
            )
        ]
        w = learn(prior)
        if not validate(w, all_data[1]):
            raise ValueError("validation failed")
        v = db.execute(
            "INSERT INTO models(weights) VALUES(?)", (json.dumps(w, allow_nan=False),)
        ).lastrowid
        db.executemany(
            "INSERT INTO members VALUES(?,?,?)",
            [(v, name, k) for name, k in sorted(members)],
        )
        db.execute("UPDATE active SET version=?", (v,))
        return v


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("db", type=Path)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("run")
    a.add_argument("name")
    a.add_argument("path", type=Path)
    a.add_argument("--limit", type=int)
    a.add_argument("--adaptive", action="store_true")
    a.add_argument("--calibration", type=Path)
    a.add_argument("--profiles", type=Path)
    a.add_argument("--probe-log", type=Path)
    a = sub.add_parser("train")
    for key in ("fit", "check", "fit_json", "check_json"):
        a.add_argument(key)
    sub.add_parser("restore").add_argument("version", type=int)
    a = p.parse_args()
    db = open_db(a.db)
    try:
        if a.cmd == "run":
            ingest(
                db,
                a.name,
                a.path,
                a.limit,
                a.adaptive,
                a.calibration,
                a.profiles,
                a.probe_log,
            )
            v, state, done = db.execute(
                "SELECT version,state,done FROM runs WHERE name=?", (a.name,)
            ).fetchone()
            print(
                json.dumps(
                    dict(
                        version=v,
                        calibration=json.loads(state).get("calibration"),
                        profiles=json.loads(state).get("profiles"),
                        transitions=json.loads(state).get("transitions"),
                        offset=json.loads(state)["n"],
                        done=bool(done),
                        events=results(db, a.name),
                    )
                )
            )
        elif a.cmd == "train":
            print(
                train(
                    db,
                    a.fit,
                    a.check,
                    *[
                        json.loads(Path(f).read_text(encoding="utf8"))
                        for f in [a.fit_json, a.check_json]
                    ]
                )
            )
        else:
            restore(db, a.version)
    finally:
        db.close()
