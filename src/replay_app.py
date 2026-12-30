"""Offline PD72 replay. The emulator receives no stored answers."""

import argparse, io, json, sys, zipfile
from .session_arm import Rebuild, Replay, SESSION, EMPTY, compare, digest
from .bundle import require


def main():
    p = argparse.ArgumentParser(
        description="IL LABS · 전하 기억과 전류 판독을 빈 가상 장치에서 재실행"
    )
    p.add_argument(
        "--fixed", action="store_true", help="입력을 고정 간격으로 재생하는 대조 시험"
    )
    p.add_argument("--json", action="store_true", help="기계 판독용 검증 결과")
    args = p.parse_args()
    if not args.json:
        print("IL LABS  /  Physical Intelligence  /  PD-72")
        print(
            "가상 Cortex-M4 · 합성 진동 · "
            + ("고정 주기" if args.fixed else "기록된 주기")
        )
        print("빈 장치에서 학습과 검증을 마친 뒤 진동을 판독합니다.", flush=True)
    with zipfile.ZipFile(sys.argv[0]) as z:
        out = Replay(io.BytesIO(z.read("cold.pi")), SESSION)
        cfg = json.loads(z.read("board.json"))
        fw = ((z.read("rom.bin"), *cfg["layout"]), cfg["symbols"])
    require(out.first == 0 and out.complete and out.version == b"PI69")

    class Device(Rebuild):
        def mail(self, vm, *a):
            n = len(self.start)
            super().mail(vm, *a)
            if not args.json and n != len(self.start):
                print(
                    "  "
                    + ("학습", "검증", "복합 진동 판독", "단일 진동 판독")[self.s]
                    + " 진행 중",
                    flush=True,
                )

    d = Device(fw, out, EMPTY, not args.fixed)
    r = d.measure()
    report = dict(
        end=r["end"],
        fixed=args.fixed,
        rows=len(d.rows),
        observations=len(d.log.raw),
        row_errors=compare(d.rows, out.rows),
        observation_errors=compare(d.log.raw, out.raw),
        winner_errors=compare(
            {k: v[:4] for k, v in d.log.raw.items()},
            {k: v[:4] for k, v in out.raw.items()},
        ),
        model_match=digest(d.learner()) == cfg["model"],
        storage_match=digest(d.store()) == cfg["media"],
    )
    ok = (
        r["end"] == [4, 3, 2059, 1]
        and len(d.rows) == 1664
        and len(d.log.raw) == 505
        and report["row_errors"] == report["observation_errors"] == 0
        and report["model_match"]
        and report["storage_match"]
    )
    report["passed"] = ok
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print(f"판정 {len(d.rows):,}건 중 차이 {report['row_errors']}건")
        print(
            f"전류 관측 {len(d.log.raw)}건 중 차이 {report['observation_errors']}건 · 승자 응답 차이 {report['winner_errors']}건"
        )
        for label, key in (("학습기", "model_match"), ("저장 사본", "storage_match")):
            print(label + (" 일치" if report[key] else " 불일치"))
        print("재현 통과" if ok else "재현 보류")
    return 0 if ok else 2
