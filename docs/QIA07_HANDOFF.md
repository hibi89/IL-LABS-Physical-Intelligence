# 파인만 인수인계 · QIA-07

2026-12-28 KST · hibi89/IL-LABS-Physical-Intelligence · research/qia-v1 · 기준 a2f316be1f06a6f21a98cfb704c8fd9424fb599a

현재 지시가 QIA-07이면 이 문서에서 시작한다. CODEX_START.md의 첫 임무는 완료된 QIA-01의 기록이다. QIA-02의 진행 중인 재현과 인계가 있으면 먼저 마무리한다. QIA-03~06을 이 지시로 시작하지 않는다. 작업 사본에 진행 중인 실험이 있으면 덮어쓰지 말고 분리한다.

1. 원격 HEAD와 로컬 차이를 확인하고 AGENTS.md, HANDOFF.md, STATUS.md, [설계](QIA07.md), [적용 시험](QIA07_APPLICATIONS.md), src/qia/quantum.py와 reports/qia01-v1/analysis.md를 읽는다.
2. 기존 테스트를 먼저 재실행한다. 새 코드는 src/qia07/, tests/test_qia07*, configs/qia07/, reports/qia07-*/에 분리한다. QIA-01 원자료와 기존 구현은 유지한다.
3. **07-A** 6개 실수와 16차원 전이의 기준 대조 → **07-B** 검산·측정·비용 시험 → **07-C** AXI → **07-D** HELIX → **07-E** REAL LANGUAGE → **07-F** 재현과 적용 판정을 수행한다. C와 E는 A 실패와 독립이다. D의 회로 비교는 수치 검산 통과 후 진행한다. 실패한 항목은 최소 반례와 함께 격리한다.
4. smoke는 시드 7과 축소 자료로 실행한다. 본시험은 11,23,37,53,71 및 NumPy PCG64를 사용한다. 데이터를 먼저 생성하고 행 ID, 정답, 설정, 코드 SHA를 고정한다. 평가 구간을 열기 전 방법과 기준을 커밋한다. 결과를 본 뒤 바꾸면 새 실험 번호를 부여한다.

## 구현할 실행 명령

~~~powershell
python -m unittest discover -s tests -v
python -m src.qia07.run --preset smoke --out reports/qia07-smoke-01
python -m src.qia07.run --preset full --out reports/qia07-v1
python -m src.qia07.replay --run reports/qia07-v1
~~~

기존 경로는 덮어쓰지 않는다. 서로 다른 PC는 run_id를 나눈다. 위 명령은 구현 계약이며 작성 당시 실행 전이다.

## 인수 조건

- manifest.json에 KST·소스와 참조 SHA·환경·실제 CPU·OS·스레드·설정·시드·체크섬·명령을 기록한다. Windows 실기기와 다른 환경의 결과를 분리한다.
- predictions.csv에는 과제·시드·행 ID·방법·정답·결과·오류·대체 여부를, costs.csv에는 배치·반복·준비·구간별 시간·메모리를, counterexamples.jsonl에는 최초 불일치를 남긴다. 원자료는 합성만 허용한다.
- 깨끗한 사본에서 행 누락·중복·결과 변조·설정 교체를 검출하고 지표와 결론을 재계산한다. summary.md와 PORTING.md에 방법별 채택 후보·기각·보류, 적용 가능한 입력 범위, 호출 예제, 이전 방식 복귀 조건을 남긴다. 시간은 분포로 보고한다.
- 기존·신규 검사, 원본 호출과 합성 대조, 자체 검사와 독립 검수를 구분한다. 결과와 STATUS·HANDOFF를 연구 브랜치에 기록하고 최종 원격 SHA를 보고한다. 타 저장소 반영·유료 장비·배포는 이번 범위 밖이다.
