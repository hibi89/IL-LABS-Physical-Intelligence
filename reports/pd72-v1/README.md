# PD-69~72 · 빈 장치에서 최종 판정까지 다시 계산하기

**판독기가 전하 상태를 읽는 시점을 앞으로 옮겼다.** 같은 합성 세션을 다시 실행했을 때 판정 1,664건과 전류 관측 505건이 전부 일치했다. 최종 학습기 3,448바이트와 장치 저장 사본 16,384바이트의 차이도 0이었다. 검증 대상은 가상 ARM과 전하 모형이다.

## 두 종류의 시간 의존성

1. [PD-69](../../docs/PD69.md) · [결과](../pd69-v1/run.json). 네 스트림의 원문·교정·레이블에 예정 인터럽트 시각 변동을 더했다. 원문이 다 저장된 뒤에도 OUTPUT과 BARRIER 레코드에 시각을 기록했다. 재생한 판정과 관측은 모두 일치했지만 전류 경로의 최종 저장 사본은 달랐다. 고정 주기에서는 관측 5건과 판정 행 5건이 달랐고 전류 승자 응답 하나가 바뀌었다. 판정 행은 눈금을 포함한 12개 필드 전체를 비교한다. 행의 차이가 곧 분류 오답을 의미하지 않는다.
2. [PD-70](../../docs/PD70.md) · [결과](../pd70-v1/run.json). 저장 경계마다 고정 시간표상의 대기를 추가로 기록했다. 재생에서 그 대기만 빼면 승인본 전류 경로의 저장 사본은 68바이트, 학습부터 실행한 경로는 67바이트가 달랐다. 대기를 복원하면 모두 일치했다. 고전 직접 경로는 두 조건 모두 같았다. 저장 응답을 기다리는 동안 모형의 전하가 변한 뒤 메모리를 읽는 순서가 문제였다.
3. [PD-71](../../docs/PD71.md) · [결과](../pd71-v1/run.json). 저장 요청 전에 전하를 읽어 기존 작업 메모리에 두고 외부 동기화 성공 뒤에만 페이지를 확정한다. 미리 알 수 없는 저장 대기 시간을 기록할 필요가 없어졌다. 입력 시각은 여전히 필요하다. 두 저장 지점의 승인을 각각 거절했을 때 오류 42로 멈췄고 직전 장치 사본과 차이가 없었다.
4. [PD-72](../../docs/PD72.md) · [실행 결과](run.json). 새로 수집한 합성 세션과 펌웨어 ROM을 포함한 오프라인 Python 프로그램이다. 빈 메모리로 시작해 학습과 검증, 복합 및 단일 진동 판독을 수행한다. 응답은 매번 가상 회로에서 계산한다. 프로그램은 기록된 관측과 판정을 계산 뒤 대조하고, 모델과 최종 저장 사본은 원본 지문과 비교한다. 고정 주기 대조는 재현을 거절했다.

## 비용

PD-71의 두 가상 ARM 명령 수는 판독기 arm과 기록기 recorder를 합친 cpu다. 종료 시점 finish는 센서 대기, 저장, 주변장치와 연산의 겹침을 반영한 모형 눈금이다. 한 눈금은 10 ns로 가정했다. 두 연속 36.4145 ms 지연을 포함한다.

|경로|판정|판독기 명령|기록기 명령|명령 합계|종료 눈금|시각 추가 B|
|---|---:|---:|---:|---:|---:|---:|
|승인본 전류|640|9,157,553|866,030|10,023,583|25,317,949|72|
|승인본 고전 직접|640|8,676,419|866,030|9,542,449|25,195,231|64|
|학습부터 전류|1,664|28,830,225|2,252,424|31,082,649|53,438,091|136|

동일한 640건에서 전류 경로는 명령 5.04%를 더 썼고 모형 종료도 0.49% 늦었다. 보류 129건, 전류 경로 고전 보조 13건이다. PD-71에서 입력과 판정을 기록한 뒤 재생하는 시간은 표에 포함되지 않는다. 파일 조립, 시각 관리, 호스트 계산과 실물 전력은 전체 장치 비용으로 계측되지 않았다.

이전 PD-64와 PD-68 보고서에서 combined를 명령 수로 잘못 불렀다. 해당 필드는 판독기의 저장과 주변장치 대기까지 포함한다. 원자료는 유지하고 두 보고서의 설명을 정정했다. 이전 결과의 순수 명령 수는 combined − total + arm이다.

## 로컬 재현

PowerShell 7, Python 3.11, NumPy 2.3.5, Unicorn 2.1.4, pyelftools 0.32, Zig 0.13.0을 사용했다. 저장소 루트에서 아직 없는 대상 경로로 만든다.

~~~powershell
New-Item -ItemType Directory ../session-build
./src/embedded/build_standalone.ps1 -Destination ../session-build -Window
./src/embedded/build_standalone.ps1 -Destination ../session-build -Sync
./src/embedded/build_guard.ps1 -Destination ../session-build
./src/embedded/build_standalone.ps1 -Destination ../session-build -GapCode
./src/embedded/build_standalone.ps1 -Destination ../session-build -GapCode -Direct
./src/embedded/build_standalone.ps1 -Destination ../session-build -EarlySample
python -m unittest discover -s tests -q
python -m src.session_arm ../session-build --replay reports/pd69-v1
python -m src.barrier_arm ../session-build --replay reports/pd70-v1
python -m src.early_arm ../session-build --replay reports/pd71-v1
python -m src.pack_replay ../session-build ../PD72.pyz
python ../PD72.pyz --json
python ../PD72.pyz --fixed --json
~~~

마지막 고정 주기 대조는 차이를 검출해 종료 코드 2를 반환한다. 재생에 저장소와 Zig는 필요하지 않다. Python, NumPy, Unicorn, pyelftools는 설치돼 있어야 한다. 새 형식은 기존 판독기와 구분한다. 미완성 파일은 전체 재생을 거절한다. 이번 재생본은 내장한 완전한 합성 세션을 사용하며 실제 센서 수집기나 외부 파일 범용 판독기는 아니다.

연구 브랜치 80cc128을 같은 PC에 새로 복제해 110개 테스트를 통과했다. 펌웨어 재빌드 후 PD-69~71의 run.json이 모두 일치했다. 다시 만든 PD-72는 324,351바이트 전체가 같았다. 저장소 밖에서 새 프로세스로 실행한 두 조건의 결과와 프로그램 지문은 run.json에 기록했다. 자체 재현이며 독립 검수와 실물 검증은 남아 있다.
