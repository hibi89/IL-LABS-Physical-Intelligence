# 연구 현황 · 2026-12-30 KST

**[설계 v3](docs/REVERSE_DESIGN.md) · [PD-10·11 결과](reports/pd11-v1/README.md)** · 두 전압 비교 모형과 고전 직접 비교 모두 신규 정상 5,120건 정답. 낮은 문턱에서 배경 검토 8건. 다음 시험은 폭이 있는 봉우리의 검출 시점과 판독 오차다.

**[PD-07~09 · 중단 복구와 재현](reports/pd09-v1/README.md)** · 동일한 5,120건에서 논리 기록량 63.69% 감소. 프로세스 강제 종료 시험 2개 흐름 각 16건 일치. 재생 가능한 입력이 필요하다.

**[PD-05·06 · 정수 판독기와 ARM 실행 결과](reports/pd06-v1/README.md)** · [C 코드](src/embedded/) · [재현기](src/verify_arm.py)

2026-12-30 KST · Cortex-M4 명령어 에뮬레이션에서 30,720개 출력 대조 통과. 눈금 0.25는 모형에서만 채택한 후보이다. 시연 HTML은 PD-04 판본이며 실제 센서·전원 차단 복구·장치 전력은 미검증이다.

**[전하의 기억 · 독립 실행 HTML](reports/pd04-v1/Physical-Intelligence.html)** · [PD-02~04 결과와 재현](reports/pd04-v1/README.md)

연속 합성 입력, 판독, 보정, 추가 학습과 구판 복원을 연결했다. ±2% 편차에서 512건당 CPU 모사 1.721 → 0.601 ms, 단순 직접 비교 0.164 ms. 물리 모사의 속도 우위는 없었다. 장치와 전력은 미검증이다.

**[최종 목표에서 역산한 설계 v2](docs/REVERSE_DESIGN.md)** · [PD-01 연결 시험](reports/pd01-v1/README.md)

최종 판정부터 입력까지 한 번에 연결하고 실패한 사건에서 개선점을 찾는다. CPU가 모든 판정을 대신해도 최종 성적만 보면 구별할 수 없었다. PD-02에서 보류 기준과 기억 시간상수를 함께 비교했다. 실물 성능은 미확인이다.

## 현재 우선순위 · 독립 장치와 GitHub 기록

[물리 연산 장치 목표 설계](docs/PHYSICAL_DEVICE.md)를 기준으로 진행한다. 통합은 해총 담당이다. 아래의 기존 실행 순서와 제품 연결 계획은 이전 기록으로 보존한다. QIA-07은 설계 보존, 진동 분류 모형은 PD-04까지 진행했다. 장치 제작·실측은 NOT_RUN이다.

재개할 때 원격 research/qia-v1과 로컬 변경을 먼저 대조한다. 실험 전 소스와 기준, 실험 후 원자료·실패·재현 결과를 구분해 기록한다. README·STATUS·HANDOFF를 함께 갱신하고 푸시 뒤 원격 SHA를 대조한다.

## 이전 기록

## 광자 지연 참고 실험 · 2026-12-30 KST

[photon-delay-v1](reports/photon-delay-v1/README.md) · 원본 ZIP 14개 파일 대조 PASS · CPU 모사 자체 검사 10/10 PASS · 재생성한 CSV 8개와 JSON 1개 일치 PASS · 실기기·독립 검수 NOT_RUN. QIA 실적 집계에서 제외한다.

## QIA-07 · 2026-12-28 KST

[상세설계](docs/QIA07.md)와 [실행 인계](docs/QIA07_HANDOFF.md) 작성. 구현 후보 0/6. 07-A부터 시작하며 07-C·E는 독립 진행 가능. 검증과 성능은 UNASSESSED, 실기기·타 프로젝트 반영은 NOT_RUN.

## QIA-01 종료 기록

research/qia-v1 · [QIA-01 결과 분석](reports/qia01-v1/analysis.md) · [인계](HANDOFF.md)

|단위|자체 검사|근거|
|---|---|---|
|PI-01 데이터|PASS|예시·경계·행 ID 복원·분할 중복|
|PI-02 고전|PASS|FIFO 전수 정답, 대조군 5개|
|PI-03 회로|PASS|단계별 물리성·블록 축약·별도 계산식 대조|
|PI-04 판독|PASS|공통 표본·학습 통계·동점 선택|
|PI-05 평가|PASS|41조건 × 5시드, 비용 205행|
|PI-06 재현|PASS|깨끗한 f4ad076 복제본, 판정·예측·보조 표 일치|
|기억 선별|PASS|5/5 양수, 중앙값 +10.9375%p|
|주 모사 도입|FAIL|FIFO가 정확도·시간·메모리 우위|
|독립 검수·실기기·실모델·외부 협업|NOT_RUN|별도 증거 없음|
|AXI 도입·배포|HOLD|연결하지 않음|

구현 6/6. 소스 3a715c1, 소규모 결과와 추가 검산 b56c583, 본시험 원자료 f4ad076. QIA-01 종료 당시 QIA-02 이후 미착수. 이후 QIA-02 원자료는 40a015f에 기록됐다.

## QIA-02 종료 기록

[분석](reports/qia02-v1/analysis.md) · [재검증](reports/qia02-r1/summary.md). v1 기능 PASS, 입력 1회 최초 도착 선별 PASS. QIA-02-R에서 정규화 생략 고전 방식이 다섯 시드 모두 더 빨라 최초 도착 속도 우위 FAIL. 최빈은 직접 argmax 우위. 재검증 메모리 비교 HOLD. 15개 검사와 두 재현 PASS. 외부 검수·장치·AXI NOT_RUN.
