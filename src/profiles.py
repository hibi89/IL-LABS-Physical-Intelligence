"""Retrospective profile selection for known positive impulse channels."""

import hashlib
import numpy as np
from .calibration import reference
from .lookup import filter_block


def parse(raw):
    if len(raw) != 5 * 2048:
        raise ValueError("expected 5 calibration pairs")
    profiles = [reference(raw[i : i + 2048])[1] for i in range(0, len(raw), 2048)]
    if len({c[0] for c in profiles}) != 5:
        raise ValueError("duplicate delay")
    return hashlib.sha256(raw).hexdigest(), profiles


def select(raw, profiles):
    streams = np.array([filter_block(raw, c)[0] for c in profiles], dtype=np.int32)
    y = np.empty(len(raw), dtype=np.int32)
    spans = []
    switches = []
    chosen = []
    for i in range(0, len(raw), 128):
        end = min(i + 128, len(raw))
        block = streams[:, max(0, i - 64) : end + 64]
        residual = np.minimum(block + 369, 0).astype(np.int64)
        k = int(np.argmin((residual * residual).sum(1)))
        if chosen and k != chosen[-1]:
            spans.append((max(0, i - 128), min(i + 128, len(raw))))
            switches.append(i)
        chosen.append(k)
        if block[k].min() < -0.17 * 4096:
            spans.append((i, end))
        y[i:end] = streams[k, i:end]
    mask = np.zeros(len(raw), dtype=np.uint8)
    for a, b in spans:
        mask[a:b] = 1
    edges = np.flatnonzero(np.diff(np.pad(mask, (1, 1))))
    return y.tolist(), dict(
        chosen=chosen, switches=switches, review=edges.reshape(-1, 2).tolist()
    )


def quarantine(rows, info):
    for r in rows:
        if r["final"] < 0:
            continue
        if any(a <= r["at"] and r["start"] - 23 < b for a, b in info["review"]):
            r["candidate"] = r["final"]
            r.update(reason="profile uncertainty", final=-1)
            r.pop("memory", None)
