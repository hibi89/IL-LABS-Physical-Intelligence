# 연구 현황 · 2026-12-30 KST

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
