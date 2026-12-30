"""Record or inspect a fixed-profile acquisition without an emulator."""

import argparse, json
from pathlib import Path
from .chain_tape import Ledger, Prefix, COUNTS, PROBES, Hold, header, packet, require


def inspect(path, key, s):
    with path.open("rb", buffering=0) as f:
        r = Prefix(f, key, s)
        return dict(
            stream=s,
            status="complete" if r.saved == COUNTS[s] else "hold",
            expected_frames=COUNTS[s],
            verified_frames=r.saved,
            verified_samples=r.saved * 64,
            unverified_tail_bytes=r.tail,
            last=r.last,
        )


def metadata(path, size):
    with path.open("rb") as f:
        b = f.read(size + 1)
        require(len(b) == size)
        return b


def record(path, key, s, source, probes, labels):
    import io
    from .chain_tape import anchor, seal

    opening = header(s, probes, labels)
    Prefix(io.BytesIO(opening + seal(anchor(key, s), 0, opening)), key, s)
    dropped = 0
    with path.open("xb", buffering=0) as f:
        writer = Ledger(f, key, s)
        writer.append(opening)
        for i in range(0, COUNTS[s], 16):
            block = source.read(16 * 128)
            if len(block) != 16 * 128:
                dropped = len(block)
                break
            writer.append(
                b"".join(
                    packet(s, i + j, block[128 * j : 128 * (j + 1)]) for j in range(16)
                )
            )
    status = inspect(path, key, s)
    status["uncommitted_input_bytes"] = dropped
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["record", "inspect"])
    parser.add_argument("file", type=Path)
    parser.add_argument(
        "--session", required=True, help="16-byte session ID in hexadecimal"
    )
    parser.add_argument("--stream", type=int, choices=range(4), required=True)
    parser.add_argument(
        "--input", type=Path, help="signed 16-bit little-endian sample file"
    )
    parser.add_argument("--probes", type=Path)
    parser.add_argument("--labels", type=Path)
    args = parser.parse_args()
    try:
        key = bytes.fromhex(args.session)
        require(len(key) == 16)
        if args.action == "inspect":
            if args.input or args.probes or args.labels:
                parser.error("inspect takes no source files")
            status = inspect(args.file, key, args.stream)
        else:
            if (
                not args.input
                or not args.probes
                or bool(args.labels) != (args.stream < 2)
            ):
                parser.error(
                    "supply input and probes, plus labels only for streams 0 and 1"
                )
            with args.input.open("rb") as src:
                require(args.input.stat().st_size <= COUNTS[args.stream] * 128)
                status = record(
                    args.file,
                    key,
                    args.stream,
                    src,
                    metadata(args.probes, PROBES),
                    metadata(args.labels, 512) if args.labels else b"",
                )
    except (OSError, ValueError) as exc:
        print(json.dumps(dict(status="hold", error=type(exc).__name__)))
        return 2
    print(json.dumps(status))
    return 0 if status["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
