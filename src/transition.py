"""Retrospective change-point estimation with measured eight-pulse responses."""

import hashlib, struct
import numpy as np
from .trigger import estimate, BLOCK
from .lookup import filter_block, table


def locate(raw, old, c, lut):
    # Independent candidates use the same old tail until their switch.
    d, _, _, a = c
    n = len(raw)
    x = np.asarray(raw, dtype=np.int64)
    if np.any(abs(x) > 8192):
        raise ValueError("range")
    mag = np.asarray(lut, dtype=np.int64)[abs(x)] * np.sign(x)
    base = np.asarray(old, dtype=np.int64)
    cost = np.r_[0, np.cumsum(np.minimum(base[-n:] + 200, 0) ** 2)]
    memory = np.tile(base[:d, None], (1, n + 1))
    for j in range(n):
        slot = memory[j % d]
        f = slot[: j + 1] * a
        v = mag[j] - np.sign(f) * ((abs(f) + 8192) >> 14)
        cost[: j + 1] += np.minimum(v + 200, 0) ** 2
        slot[: j + 1] = v
        slot[j + 1 :] = base[d + j]
    best = np.flatnonzero(cost == cost.min())
    return int(best[len(best) // 2])


def restore_signal(raw, measure, method="11"):
    current = estimate(measure(0, 8), 8)
    lut = table(current).tolist()
    result = []
    info = dict(review=[], changes=[[0, current]], splits=[])
    last = 0
    for i in range(0, len(raw), BLOCK):
        end = min(i + BLOCK, len(raw))
        history = ([0] * 15 + result[-15:])[-current[0] :]
        block, _ = filter_block(raw[i:end], current, history, lut)
        result.extend(block)
        if min(block) >= -540:
            continue
        current = estimate(measure(end, 8), 8)
        info["changes"].append([end, current])
        lut = table(current).tolist()
        d = current[0]
        if method[0] == "1":
            start = max(last, end - 256)
            old = [0] * max(0, d - start) + result[max(0, start - d) : end]
            cut = start + locate(raw[start:end], old, current, lut)
            center = cut
        else:
            cut = i
            center = (i + end) // 2
        history = ([0] * d + result[max(0, cut - d) : cut])[-d:]
        result[cut:] = filter_block(raw[cut:end], current, history, lut)[0]
        last = end
        info["splits"].append(cut)
        a, b = (
            (center - 8, center + 16) if method[1] == "1" else (i - BLOCK, end + BLOCK)
        )
        info["review"].append([max(0, a), min(len(raw), b)])
    return result, info


def flag(rows, info, narrow=True):
    if not narrow:
        from .profiles import quarantine

        quarantine(rows, info)
        return
    for r in rows:
        if r["final"] >= 0 and any(
            a <= r["end"] and r["start"] < b for a, b in info["review"]
        ):
            r.update(candidate=r["final"], final=-1, reason="calibration transition")
            r.pop("memory", None)


def replay(raw, records, method="11"):
    offset = 0

    def measure(at, n):
        nonlocal offset
        if (
            offset + 264 > len(records)
            or struct.unpack_from("<Q", records, offset)[0] != at
        ):
            raise ValueError("missing or misaligned measurement")
        rows = np.frombuffer(
            records, dtype="<i2", offset=offset + 8, count=128
        ).reshape(8, 16)
        offset += 264
        return rows

    values, info = restore_signal(raw, measure, method)
    if offset != len(records):
        raise ValueError("unused measurements")
    return values, info
