# PD-73~76 · 저장이 늦어지면 물리 판정은 달라지는가

**이번 합성 진동에서는 전류 관측 505건 중 8건이 달라졌고 최종 분류는 같았다.** 빈 가상 장치에서 학습과 검증을 거친 뒤 첫 시험의 네 번째와 다섯 번째 원문 쓰기만 각각 36.4145 ms에서 1.5 ms로 바꿨다. 판정 행은 시각 등을 포함하므로 분류와 따로 비교했다. [실행 결과](run.json)

|재생 조건|판정 행 차이 / 1,664|전류 관측 차이 / 505|분류 차이|쓰기 횟수|마지막 대기 전 종료 ms|
|---|---:|---:|---:|---:|---:|
|기록대로|0|0|0|92|533.10227|
|지연 단축|8|8|0|90|465.39669|

두 경우 모두 모델과 장치 저장 사본은 같았다. 지연을 바꾸자 전체 파일과 종료 시각이 달라져 프로그램이 재현을 거절했다. 같은 분류가 나와도 측정 자체를 재현했는지는 별도로 확인해야 한다. 한 쌍의 실험으로 일반적인 분류 안정성을 판단할 수 없다.

## 원인을 따라 바꾼 설계

- [PD-73](../../docs/PD73.md) · [결과](../pd73-v1/run.json). 판정 200행, 관측 160개, 예외 시각 128개를 가상 Cortex-M4의 C 코드로 관리한다. 저장 요청 시점까지의 자료만 고정하고 동기화 후 일치하는 승인 번호를 받아야 해제한다. 이 단계에서는 처리 명령만 세고 판독기 시각은 그대로 뒀다.
- [PD-74](../../docs/PD74.md) · [결과](../pd74-v1/run.json). 출력 명령을 판독기 시간에 직렬로 더하니 기존 입력 시각만 재생한 승인본 전류 경로에서 순차 탐색은 8건, 이분 탐색은 9건의 관측이 달라졌다. 같은 저장 시간표를 넣어 처음부터 실행하면 두 방식과 세 조건의 파일이 모두 일치했다. 학습부터 실행한 최장 구간 선택 호출은 2,841명령에서 231명령으로 91.9% 줄었다. 전체 명령은 31,455,442개에서 31,456,261개로 819개 늘었다. 호출 지연을 줄인 효과만 인정한다.
- [PD-75](../../docs/PD75.md) · [결과](../pd75-v1/run.json). 직전 쓰기의 모형 소요 시간을 다음 레코드에 4바이트로 남긴다. 판독 시점과 저장 지연을 세션에서 복원했다. 최종 쓰기는 다음 기록이 없으므로 승인본 두 조건에서 1.2524 ms, 학습부터 실행할 때 1.3929 ms를 제외해 비교했다. 세 조건 모두 모델, 저장 사본, 파일, 판정과 관측, 보정한 종료 시점이 일치했다. 승인본은 시작 사본이 따로 필요하다.
- [PD-76](../../docs/PD76.md) · [실행 코드](../../src/device_app.py). 합성 세션과 세 ROM을 묶었다. 외부 시간표 없이 빈 상태에서 입력부터 다시 처리한다. 원래 판정과 측정은 대조에만 쓴다. 실행본은 338,648바이트다.

## 비용 비교

같은 승인본에서 시작한 640건끼리 비교한다. 명령은 가상 ARM 세 구성요소의 합이다. 종료 시각은 10 ns 눈금의 모형으로 저장과 입력 대기, 주변장치의 겹침을 반영하며 마지막 대기를 포함한다.

|조건|판독|입력 기록|출력 제어|합계|종료 ms|파일 B|
|---|---:|---:|---:|---:|---:|---:|
|전류 640건|9,157,553|866,030|177,964|10,201,547|253.25861|109,780|
|고전 직접 640건|8,676,419|866,030|122,140|9,664,589|252.01979|97,600|
|학습부터 전류 1,664건|28,830,105|2,252,424|373,732|31,456,261|534.49517|265,840|

전류 경로가 고전 직접보다 536,958명령(5.56%) 더 들었다. 판독에서 481,134개, 출력에서 55,824개가 늘었다. 다음 최적화는 판독에서 시작한다. 505개 관측을 지워 비용을 낮추면 검증 범위가 달라진다.

입력 32 KiB, 판독 16 KiB, 출력 16 KiB는 분리된 가상 메모리다. 이분 탐색의 출력 정적 영역 16,064바이트와 관측한 스택 64바이트는 이 조건에서 예산 안에 들었다. 실제 단일 칩 배치와 최악 스택은 미검증이다. 파일 해시, 전송 드라이버, 시각 수집과 사건 배치는 호스트에 남아 있다. [호스트 쓰기 시간](../pd75-v1/timing.json)은 재현에 쓴 모형 시간과 구분한다. 기존 3회 연속 장기 지연 포화도 미해결이다. 실센서, 실물 전류, 에너지 우위와 독립 검수는 미확인이다.

## 재현

PowerShell 7, Python 3.11, NumPy 2.3.5, Unicorn 2.1.4, pyelftools 0.32, Zig 0.13.0을 사용했다. 저장소 루트에서 새 경로로 빌드한다.

~~~powershell
New-Item -ItemType Directory ../device-build
./src/embedded/build_standalone.ps1 -Destination ../device-build -Window
./src/embedded/build_standalone.ps1 -Destination ../device-build -Sync
./src/embedded/build_guard.ps1 -Destination ../device-build
./src/embedded/build_standalone.ps1 -Destination ../device-build -GapCode
./src/embedded/build_standalone.ps1 -Destination ../device-build -GapCode -Direct
./src/embedded/build_standalone.ps1 -Destination ../device-build -EarlySample
./src/embedded/build_output.ps1 -Destination ../device-build
./src/embedded/build_output.ps1 -Destination ../device-build -Bisect
$env:PI_OUTPUT_BUILD="../device-build"
python -m unittest discover -s tests -q
python -m src.output_arm ../device-build --replay reports/pd73-v1
python -m src.serial_output ../device-build --replay reports/pd74-v1
python -m src.receipt_arm ../device-build --replay reports/pd75-v1
python -m src.pack_device ../device-build ../PD76.pyz
python -X utf8 ../PD76.pyz --json
python -X utf8 ../PD76.pyz --short --json
~~~

생성 후에는 Python과 위 Python 의존성만 필요하다. 기본 실행은 0, 지연 단축 대조는 차이를 검출해 2를 반환한다. 내장 합성 세션 전용이다.

같은 PC에서 연구 브랜치 409eb34를 새로 복제해 펌웨어를 재빌드했다. 테스트 113개를 통과했다. 두 펌웨어에서 원형 버퍼를 한 바퀴 넘겨 같은 시각이 반복되는 71개 경계와 잘못된 승인을 검사했다. PD-73~75 재현 세 건 모두 통과했고 다시 생성한 PD-76은 338,648바이트 전체가 같았다.
