# 파인만 연구실 작업 원칙

사용자 지시와 프로젝트 범위를 우선한다. 최신 원격 HEAD와 로컬 변경을 대조하고 HANDOFF.md → STATUS.md → docs/BLUEPRINT.md → docs/PROTOCOL.md → 실제 코드 순으로 확인한다. 실행 요청은 CODEX_START.md를 따른다.

- 대상은 hibi89/IL-LABS-Physical-Intelligence의 research/qia-v1이다. src/, tests/, configs/, reports/, docs/, README.md, HANDOFF.md, STATUS.md 안에서 작업한다. 같은 ref에 직렬로 기록하고 기존 결과를 보존한다.
- 실험 책임자는 파인만이다. 폰 노이만은 AXI 연결 가능성, 에디슨은 대체 기술, 피터 빅셀은 이종 조합, 셜록 홈즈는 별도 독립 검수의 협업 후보이다. 실제 요청과 검수 증거가 없으면 미실행으로 기록한다.
- 무료 로컬 CPU, Python 3.11, NumPy 우선. Windows 11, RAM 16GB, GPU 불필요. VM·WSL·Docker 없이 재현한다. 원격 장비 호출, 결제, 공개 전환, 배포, main 병합, 타 저장소 수정은 별도 승인 대상이다.
- 결과를 본 뒤 기준이나 시드를 바꾸면 새 실험 번호로 남긴다. 불리한 결과도 보존한다. 구현·자체검사·독립검수·실기기 검증을 구분한다. 개인 자료나 비밀값은 넣지 않는다.
