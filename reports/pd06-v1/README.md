# PD-05·06 | 작은 제어기에서 판독하기

연속 신호를 한 표본씩 받아 24표본을 기억하고 두 번째 신호가 온 시점의 창을 고정한다. 최소 15표본을 더 기다린 뒤 분류한다. 이 대기가 끝나기 전 입력이 끊기면 미완료로 표시한다. 신호 자체가 불완전할 때와 판독 차이가 작을 때를 구분한다. 전자는 검토 대상으로 남기고 후자만 CPU가 다시 계산한다.

## 1. 누락과 가짜 충격

[PD-05 사전 규약](../../docs/PD05.md) · [원자료](../pd05-v1/rows.json) · 소스 db61836, 결과 df3ab02

시드 1101~1105에서 정상 2,560건의 두 충격 위치를 모두 찾았다. 별도 훼손 시험은 시드당 정상 128건과 손상 384건으로 구성했다. 첫 두 점을 바로 읽으면 추가 충격과 7표본 뒤 대체 신호에서 잘못된 쌍 1,280건이 나왔다. 늦춰 읽고 허용 간격을 검사하니 오인 쌍은 0건, 손상 검토 1,920건, 정상 유지 640건이었다. 누락된 신호 하나를 자동 복원했다는 의미는 없다.

**구별할 수 없는 경우**도 남는다. 첫 신호 뒤 4표본에서 둘째 신호가 사라지고 원래와 같은 크기의 잡음이 그 자리를 채우면, 정상 입력과 관측값이 같다. 추가 센서나 송신 기록 없이 이 둘을 구분할 수 없다. 또한 이번 조건은 사건 사이에 무음이 있어 독립적으로 묶기 쉽다.

## 2. 표시가 같아도 판단이 달라진다

PD-05에서 시계 한 눈금이 4일 때 최종 오판은 없었으나 연속 판독의 보류 38건이 확정으로 바뀌었다. 따라서 최종 오판율만으로 선정한 4를 실물 사양에 쓰지 않았다.

[PD-06 사전 규약](../../docs/PD06.md) · [요약](summary.json) · [원자료](rows.json) · 소스 f2500e6, 결과 e551738

PD-06은 새 정상 입력 2,560건에서 두 도착 시각의 차이에 한 눈금과 수치 오차 상한을 더해 보류했다. ‘보류 해제’는 연속 모형이 보류한 건을 회로가 확정한 횟수다.

|눈금|기존 보류 해제|정수판 보류 해제|기존 최종 오판|정수판 최종 오판|정수판 CPU 재판정|
|---|---:|---:|---:|---:|---:|
|0.25|0|0|0|0|204|
|1|0|0|0|0|506|
|4|57|0|1|0|1,072|

후보는 **0.25 모형 단위**다. 모든 시드에서 재판정이 15% 이하였고 오판과 보류 해제가 없었다. 눈금 4의 오판을 막기 위해 재판정이 기존 192건에서 1,072건으로 늘었다. 같은 입력의 단순 간격 비교도 전수 정답이었다. 이 장치를 채택할 속도·전력 근거는 없다. 시간 단위를 실제 초로 환산하지 않았다.

## 3. 어디까지 실행했나

[정수 커널](../../src/embedded/fixed.h) · [표본 처리](../../src/embedded/pulse.c) · [ARM 시험 정의](../../docs/PD06-ARM.md) · [에뮬레이터 결과](arm.json)

- Windows 호스트에서 C와 Python을 대조했다. 송신 시점, 사건 양끝, 사유, 첫 판단, 최종 판단과 네 채널 정수 시계가 일치했다. 정수판은 선형 회로를 정수 행렬로 축약한 소프트웨어다.
- Cortex-M4 Thumb로 링크한 시험 프로그램의 코드 영역은 1,086바이트다. 상태 136바이트, 모델 400바이트, 출력 한 건 56바이트다. 코드 영역과 구조체 크기는 전체 플래시와 최대 RAM 사용량이 아니다.
- ARM 에뮬레이터에서 정상·손상 각 2,560건 × 눈금 3종 × 연속·상태 이전 2방식으로 총 30,720개 출력을 대조했다. 같은 사건을 조건별로 반복한 수다. 상태 이전은 동일 모델의 RAM 스냅샷을 호스트가 복사한 시험이다. 실제 플래시, 전원 차단, 센서, 장치 속도와 전력은 미검증이다. 검산과 에뮬레이션은 자체 검사다.
- 기존 [PD-04 시연판](../pd04-v1/README.md)은 이전 실험의 재현용으로 유지한다. 이번 판독 규칙은 C·Python 경로에 있다.

## 재현

저장소 루트에서 Python 3.11, NumPy 2.3.5, Zig 0.13.0, Unicorn 2.1.4와 pyelftools 0.32를 사용했다. 첫 빌드에서는 격리된 컴파일러의 쓰기 오류와 링커의 진입점 누락이 발생했다. 쓰기가 가능한 로컬 캐시와 링커 스크립트, _start 심볼을 사용해 재빌드했다. 생성물은 저장소 외부에 둔다. 시험 ELF는 보드에 기록하는 파일이 아니다.

~~~powershell
python -m unittest discover -s tests -q
zig cc -std=c11 -Wall -Wextra -Werror -O2 -ffp-contract=off -Isrc/embedded src/embedded/pulse.c tests/pulse_host.c -o ../verify05.exe
python -m src.pulse --host ../verify05.exe --replay reports/pd05-v1
zig cc -std=c11 -Wall -Wextra -Werror -O2 -DPI_FIXED -Isrc/embedded src/embedded/pulse.c tests/pulse_host.c -o ../verify06.exe
python -m src.fixed --host ../verify06.exe --replay reports/pd06-v1
zig cc -target thumb-freestanding-eabi -mcpu=cortex_m4 -ffreestanding -fno-stack-protector -nostdlib -Oz -DPI_FIXED -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/pulse.c src/embedded/arm_test.c -o ../pd06.elf
python -m src.verify_arm ../pd06.elf
~~~

생성한 C 실행 파일이 없다면 --host와 해당 경로를 생략해 Python 재계산만 할 수 있다.
