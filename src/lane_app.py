"""PD82. Replay the digitizer path with selectable faults."""

import argparse, json, sys, zipfile
from unittest.mock import patch
from . import device_app
from .race_first import wiring, device

MODES = {
    "normal": "정상 배선",
    "late": "128회 측정 뒤 디지털 채널 이동",
    "upstream": "번호 부착 전 채널 이동",
    "missing": "승자 신호 없음",
}


def experiment(z, mode, say):
    counts = {}

    def measure(path, *args):
        result = device.run_device(path, *args)
        with path.open("rb") as f:
            out = device.Replay(f, device.SESSION)
            rows = [v for (s, k), v in out.rows.items() if s >= 2 and v[3] == 0]
            counts.update(
                eligible=len(rows),
                current=sum(v[7] == 0 for v in rows),
                fallback=sum(v[7] == 1 for v in rows),
                held=sum(v[6] < 0 for (s, k), v in out.rows.items() if s >= 2),
            )
        return result

    with patch.object(device, "DeviceOutput", wiring(mode, True)), patch.object(
        device_app, "run_device", measure
    ):
        r = device_app.experiment(z, False, say)
    r.pop("short")
    r.update(mode=mode, **counts)
    return r


def main():
    p = argparse.ArgumentParser(description="진동 판독과 채널 이상 시험")
    p.add_argument(
        "--mode",
        choices=list(MODES),
        default="normal",
        help=" / ".join(f"{k} {v}" for k, v in MODES.items()),
    )
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    def say(s):
        if not args.json:
            print(s, flush=True)

    say("IL LABS · PD-82 · 합성 진동과 가상 ARM")
    say(MODES[args.mode])
    with zipfile.ZipFile(sys.argv[0]) as z:
        r = experiment(z, args.mode, say)
    if args.json:
        print(json.dumps(r, sort_keys=True))
    else:
        say(
            f"유효한 두 봉우리 {r['eligible']}건 중 전류 직접 판정 {r['current']}건 · 고전 복귀 {r['fallback']}건"
        )
        say(
            f"시험 640건 중 보류 {r['held']}건 · 전체 {r['rows']:,}행 중 정상 분류와 차이 {r['class_changes']}건"
        )
        say(
            f"전류 관측 {r['observations']}건 중 원문 차이 {r['observation_errors']}건 · 모형 명령 {r['cpu']:,}개"
        )
        say(
            "마지막 저장 대기를 제외한 원본 재현 "
            + ("통과" if r["passed"] else "불일치")
        )
        say("번호 부착 전의 채널 오류는 이 회로에서 검출하지 못합니다.")
    return 0 if r["passed"] else 2
