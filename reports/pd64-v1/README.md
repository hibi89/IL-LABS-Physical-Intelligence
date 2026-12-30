# PD-60~64 · 기록기가 밀려도 다음 진동을 받는 조건

**설계 선택** · 가상 판독기는 16 KiB를 유지한다. 별도 기록기에 20 KiB가 있다면 원문을 우선한다. 16 KiB에서 진동에 한해 적응형 압축을 후보로 둔다. 압축률을 모르는 입력에 대해서는 용량을 보장할 수 없다.

## 어느 조건에서 멈췄나

가상 기록기에서 64개씩 들어오는 정수 표본과 CRC를 한 블록으로 묶었다. 한 블록은 132바이트, 도착 간격은 320 µs다. 저장이 끝나기 전에는 16블록을 복원했어도 공간을 비우지 않는다. [PD-63](../pd63-v1/run.json)과 [PD-64](run.json)의 단독 시험은 같은 시간표에서 36.4145 ms 지연의 위치를 바꿨다. 각 칸은 입력 384블록 모두를 순서대로 원문과 대조하고 큐가 빈 횟수다.

|기록기 RAM과 방식|진동 3201의 24곳|추가 진동 5종 각 2곳|균등 잡음 2곳|
|---|---:|---:|---:|
|16 KiB 원문|6/24|0/10|0/2|
|16 KiB 항상 압축 시도|24/24|10/10|0/2|
|16 KiB 16블록부터 압축 시도|24/24|10/10|0/2|
|20 KiB 원문|24/24|10/10|2/2|

20 KiB 중 링 17,408바이트, 입출력과 상태 2,268바이트, 관측 스택 최대 92바이트다. 단일 지연 때 최대 130블록이 쌓였고 한 블록 더 들어갈 수 있었다. **연속 지연**을 4·5번째 묶음에 주면 진동과 잡음 모두 64블록 확정, 131블록 대기에서 포화했다. run.json의 phase -1이다. 포화 이후 데이터는 복구됐다고 간주하지 않는다. 조기 ACK와 중복 ACK 및 중복 준비 거절도 시험했다.

## 전체 장치에서 달라진 비용

[PD-60](../pd60-v1/run.json)의 1,248블록은 별도 Python 구현과 대조했다. [PD-61](../pd61-v1/run.json)은 압축 후 640건 시험을 마쳤으나 학습부터 실행하자 16블록 복원 중 입력 기한을 놓쳤다. [PD-62](../pd62-v1/run.json)는 한 블록마다 입력을 먼저 확인해 이 실패를 해소했다.

아래는 3201 네 번째 묶음의 같은 지연에서 두 가상 ARM의 명령과 판독기 저장·주변장치 대기를 합친 combined 눈금이다. PD-72에서 명령 수 표기를 정정했다. 판독·보류·기록·재개 결과를 기준과 대조했다.

|시험|16 KiB 항상 압축|16 KiB 적응형|20 KiB 원문|
|---|---:|---:|---:|
|전류 모형 640건|12,544,589|11,801,688|10,874,267|
|고전 직접 640건|11,507,017|10,764,116|9,836,695|
|학습부터 전류 모형 1,664건|37,166,563|34,546,776|32,823,569|

20 KiB 원문에서 전류 경로는 고전 직접보다 1,037,572눈금 더 썼다. 대기를 제외한 명령은 전류 10,043,201개, 고전 9,562,195개였다. 두 방식 모두 보류 129건을 포함해 기준과 일치했다. 전류 경로는 13건에서 고전 보조를 썼다. 기준 일치는 실제 분류 정확도와 별개다. 전류 경로의 적응형 대비 combined 감소는 7.86%, 명령 감소는 8.45%였고 저장 대기와 입력 간격까지 포함한 종료 시점은 22,042,981에서 22,032,987눈금으로 약 0.045%만 줄었다.

한 눈금은 명령당 10 ns를 가정했다. 결합 시험은 로컬 파일을 동기화하고 재개하되 일정 비교에는 PD-57의 고정 시간열을 쓴다. 단독 시험은 저장 완료를 모사한다. CRC 생성, 파일 조립과 호스트 제어, 실제 전류 회로·센서·장치 대기 전력은 명령 합계 밖에 있다. 물리 연산의 우위는 입증되지 않았다.

## 재현 방법

PowerShell 7, Python 3.11, NumPy 2.3.5, Zig 0.13.0, Unicorn 2.1.4, pyelftools 0.32를 사용한다. 저장소 루트에서 실행한다. 비교 대상은 run.json이며 로컬 파일의 새 측정값은 달라질 수 있다.

~~~powershell
New-Item -ItemType Directory ../rec-build
./src/embedded/build_standalone.ps1 -Destination ../rec-build -Window
./src/embedded/build_standalone.ps1 -Destination ../rec-build -Sync
./src/embedded/build_standalone.ps1 -Destination ../rec-build -Pipeline
./src/embedded/build_standalone.ps1 -Destination ../rec-build -Pipeline -Direct
./src/embedded/build_standalone.ps1 -Destination ../rec-build -FrameCRC
./src/embedded/build_standalone.ps1 -Destination ../rec-build -FrameCRC -Direct
./src/embedded/build_queue.ps1 -Destination ../rec-build
./src/embedded/build_queue.ps1 -Destination ../rec-build -Slice
./src/embedded/build_queue.ps1 -Destination ../rec-build -Slice -Wide
python -m unittest discover -s tests -q
python -m src.queue_arm ../rec-build --replay reports/pd60-v1
python -m src.paired_queue ../rec-build --replay reports/pd61-v1
python -m src.sliced_queue ../rec-build --replay reports/pd62-v1
python -m src.phase_queue ../rec-build --replay reports/pd63-v1
python -m src.wide_queue ../rec-build --replay reports/pd64-v1
~~~

연구 브랜치 b675dcf를 새로 복제해 99개 시험을 통과했다. 펌웨어를 다시 빌드해 PD-60~64 다섯 실험의 run.json이 모두 일치했다. 같은 PC에서 수행한 자체 재현이다.
