# 중단된 진동 판정의 복구

목표는 같은 입력에 대해 중단 전후의 판정과 보류를 순서대로 한 번씩 남기는 것이다. ARM 코드는 Unicorn에서 실행했다.

|시험과 코드 판본|중단 방식|관측|
|---|---|---|
|[PD-07](../../docs/PD07.md) 5f62dbe|상태와 계수를 함께 기록|[22,573,446 B](../pd07-v1/run.json)|
|[PD-08](../../docs/PD08.md) d80f1b4|모델 416 B를 분리하고 상태 228 B 교대 기록|[8,197,383 B](../pd08-v1/run.json)|
|[PD-09](../../docs/PD09.md) d4b5557|파일과 SQLite 3.45.1, 프로세스 종료|[정상·손상 각 16건 일치](run.json)|

앞의 두 시험은 각각 5,120건, 저장 중단 4,509회, 확인 누락 1,011회, 재전송 1,705회로 조건을 맞췄다. 부분 기록까지 합산한 논리 바이트가 63.69% 줄었다. 블록 단위 지우기와 실제 소모 전력은 알 수 없다.

마지막 시험은 각 입력에서 부분 저장, 송신 직전, 수신 확정 직후, 다음 수신 확정 직전에 자식 프로세스를 순서대로 종료했다. DB에 남은 건수는 각각 0, 0, 1, 1건이었다. 재개하면 16건이 되었고 한 번 더 열어도 그대로였다. 각 단계의 내용도 무중단 기준과 대조했다. 입력 변경, 다른 설정, 잘린 모델은 재개를 거부했다.

재생 가능한 입력과 고유한 흐름 번호가 필요하다. 센서에서 사라진 신호, 전원 손실, 저장 매체 손상 전반을 보장하지 않는다. 학습된 판독 계수를 보존하며 학습 중간 통계는 대상에서 제외했다.

## 재현

Python 3.11, NumPy, Unicorn 2.1.4, pyelftools 0.32, Zig 0.13.0을 준비하고 저장소 루트에서 실행한다. 상위 디렉터리에 ELF와 임시 시험 폴더를 만들 수 있어야 한다.

```powershell
zig cc -target thumb-freestanding-eabi -mcpu=cortex_m4 -ffreestanding -fno-stack-protector -nostdlib -Oz -DPI_FIXED -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/pulse.c src/embedded/recovery.c src/embedded/recovery_test.c -o ../pd07.elf
zig cc -target thumb-freestanding-eabi -mcpu=cortex_m4 -ffreestanding -fno-stack-protector -nostdlib -Oz -DPI_FIXED -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/pulse.c src/embedded/recovery.c src/embedded/compact.c src/embedded/compact_test.c -o ../pd08.elf
python -m src.recover ../pd07.elf --replay reports/pd07-v1
python -m src.compact ../pd08.elf --replay reports/pd08-v1
python -m src.power ../pd08.elf --replay reports/pd09-v1
python -m unittest discover -s tests -q
```
