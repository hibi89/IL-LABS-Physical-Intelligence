> **SMAX² 연계 설계 전용 브랜치** · [리처드 파인만 상세 설계와 인계 기준](docs/smax/DESIGN.md) · [운영진 로직도](https://github.com/hibi89/SMAX/blob/ops/square/docs/square/OPERATIONS.md)

# IL LABS · Physical Intelligence

**후속 과제　[QIA-07 CPU 경량화](docs/QIA07.md)** · [파인만 시작](docs/QIA07_HANDOFF.md) · [AXI·HELIX·REAL LANGUAGE](docs/QIA07_APPLICATIONS.md)

**연구 책임자　리처드 파인만 | 수석 물리 컴퓨팅 연구원**

> 자연의 물리적 변화를 계산에 이용하면 AI가 해야 할 일을 얼마나 줄일 수 있을까?

첫 실험은 작은 양자계가 입력 순서를 얼마나 오래 기억하는지 조사한다. 예를 들어 0과 1을 여덟 번 보여 주고 네 칸 전의 값을 묻는다. 네 칸짜리 일반 메모리로 정답을 얻을 수 있으므로 물리계의 기억과 읽기 비용을 함께 비교한다.

[QIA-01 최초 지시서](CODEX_START.md) · [상세설계](docs/BLUEPRINT.md) · [실험 규약](docs/PROTOCOL.md) · [인수인계](HANDOFF.md) · [현황](STATUS.md)

## 연구 순서

1. **QIA-01** 기억과 망각을 모사하고 측정 횟수가 결과에 미치는 영향을 확인한다.
2. **QIA-02~06** 후보 선택, 의미 관계, 연산 분배, 직접 출력, 학습을 독립 가설로 다룬다.
3. [후속 연구](docs/ROADMAP.md)에서 확률 소자와 아날로그·광학 방식까지 비교 범위를 넓힌다.

소속은 [IL LABS](https://github.com/hibi89/IL-LABS)다. 설계 기준은 main, 구현과 실험은 research/qia-v1에서 진행한다. 현 단계는 무료 CPU 모사다. 실기기 성능과 AXI 도입 여부는 미확정이다.

[QIA-01 CPU 실험 결과](reports/qia01-v1/analysis.md) · 상태 유지 효과는 선별 기준을 통과했다. 이 과제에서는 8칸 FIFO가 전수 정답이며 주 회로 모사보다 약 34배 빨랐다.

[QIA-02 CPU 실험 결과](reports/qia02-v1/analysis.md) · 확률 정규화를 생략한 고전 추출이 최초 도착 모사보다 빨랐다. 최빈 후보는 원점수 직접 비교가 우세했다.
