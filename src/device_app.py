"""PD76. Run both virtual boards including output management from one session."""

import argparse, io, json, sys, tempfile, zipfile
from pathlib import Path
from .receipt_arm import run_device, restore, sources_from, SESSION, Replay, EMPTY
from .session_arm import compare, digest
from .signal_tape import require


def experiment(z, short, announce):
    original = z.read("cold.pi")
    reference = Replay(io.BytesIO(original), SESSION)
    require(reference.first == 0)
    plan = restore(reference)
    if short:
        for i in (3, 4):
            plan[0][2]["groups"][i][1] = 1500000
    cfg = json.loads(z.read("board.json"))
    fw = ((z.read("reader.bin"), *cfg["layout"]), cfg["symbols"])
    images = [(cfg[name], z.read(name + ".bin")) for name in ("input", "output")]
    announce("빈 가상 장치에서 학습과 검증, 두 진동 시험을 실행합니다.")
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "new.pi"
        r, _, (model, store) = run_device(
            target, fw, images, EMPTY, sources_from(reference), plan, 0
        )
        actual = target.read_bytes()
    announce("새 기록을 다시 읽어 판정, 전류 관측과 장치 상태를 비교합니다.")
    out = Replay(io.BytesIO(actual), SESSION)
    row_errors = compare(out.rows, reference.rows)
    observation_errors = compare(out.raw, reference.raw)
    classes = lambda rows: {k: v[6] for k, v in rows.items()}
    report = dict(
        short=short,
        rows=len(out.rows),
        observations=len(out.raw),
        row_errors=row_errors,
        class_changes=compare(classes(out.rows), classes(reference.rows)),
        observation_errors=observation_errors,
        model_match=digest(model) == cfg["model"],
        storage_match=digest(store) == cfg["media"],
        file_match=original == actual,
        finish_before_last_wait=r["finish"],
        finish_match=r["finish"] == cfg["finish"],
        writes=r["writes"],
        cpu=r["all_cpu"],
        engine=sum(r["engine"]["cost"]),
    )
    report["passed"] = (
        out.complete
        and len(out.rows) == 1664
        and len(out.raw) == 505
        and row_errors == 0
        and observation_errors == 0
        and all(
            report[k]
            for k in ("model_match", "storage_match", "file_match", "finish_match")
        )
    )
    return report


def main():
    p = argparse.ArgumentParser(
        description="PD-76 · 장치 기록으로 전류 판정 다시 계산하기"
    )
    p.add_argument(
        "--short", action="store_true", help="두 번의 긴 쓰기를 각 1.5 ms로 바꿔 비교"
    )
    p.add_argument("--json", action="store_true")
    args = p.parse_args()

    def say(line):
        if not args.json:
            print(line, flush=True)

    say("IL LABS  /  Physical Intelligence  /  PD-76")
    say(
        "합성 진동 · 가상 ARM · "
        + ("지연 단축 대조" if args.short else "기록된 지연 재생")
    )
    with zipfile.ZipFile(sys.argv[0]) as z:
        r = experiment(z, args.short, say)
    if args.json:
        print(json.dumps(r, sort_keys=True))
    else:
        say(
            f"판정 {r['rows']:,}건 · 기록 차이 {r['row_errors']}건 · 최종 분류 차이 {r['class_changes']}건"
        )
        say(f"전류 관측 {r['observations']}건 · 차이 {r['observation_errors']}건")
        for key, title in (
            ("model_match", "학습기"),
            ("storage_match", "저장 사본"),
            ("file_match", "전체 파일"),
            ("finish_match", "마지막 쓰기 대기를 제외한 종료 시점"),
        ):
            say(title + (" 일치" if r[key] else " 불일치"))
        say(f"모형 명령 수 {r['cpu']:,}개 · 그중 출력 제어 {r['engine']:,}개")
        say("재현 통과" if r["passed"] else "재현 보류")
    return 0 if r["passed"] else 2
