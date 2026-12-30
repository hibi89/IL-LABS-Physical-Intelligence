# 충격의 반사를 두 번째 충격으로 잘못 읽는 문제

단일 양의 진동에 지연된 반사가 붙으면 실제 두 번의 충격과 비슷해진다. 단일 관측으로 두 원인을 항상 구분할 수 있다고 가정하지 않는다. 별도 교정 입력으로부터 얻은 정보와 검토율을 비용에 포함한다. 여기서 반사는 한 번 지연된 복사본이다. 다중 반사와 실제 양·음 진동은 검증하지 않았다.

## 실행기

Python 3.11과 NumPy 2.3.5 환경의 저장소 루트에서 실행한다. 첫 명령은 새 폴더에 합성 입력, 교정 파일, 학습 자료와 1번 모델을 담은 DB를 만든다.

```powershell
python -m src.mount --demo ../pd18-example
python -m src.station ../pd18-example/db run change ../pd18-example/known.q12 --adaptive --profiles ../pd18-example/profiles.cal
python -m src.station ../pd18-example/db run blind ../pd18-example/unknown.q12 --adaptive --profiles ../pd18-example/profiles.cal
```

출력의 profiles.chosen은 128표본 구간별 교정 순번(0부터), switches는 전환 표본, review는 시작 포함·끝 제외 검토 구간이다. events의 final이 -1이면 보류다. candidate가 있어도 확정값으로 사용하지 않는다. 프로필 모드는 파일 전체를 읽으며 --limit으로 나눠도 매번 전체 경로를 다시 선택한다. at은 검출 시각이며 최종 결과의 실제 전송 시각을 나타내지 않는다.

단일 조건에는 --profiles 대신 --calibration을 쓴다. [기존 사용법](../pd14-v1/README.md)과 같은 Q12 형식으로 진폭 0.5, 1 단위의 충격을 번갈아 준 16표본 기록 32개가 교정 한 세트다. 시작과 종료 세트를 이어 붙인 2048바이트가 한 조건이다. 복수 조건 파일은 지연이 서로 다른 다섯 조건을 연결한다. 중간 재개 시 입력과 교정 지문을 모두 확인한다. 센서가 실제로 이런 교정 응답을 제공한다는 가정은 확인하지 못했다.

## 검증 결과

- [PD-15](../../docs/PD15.md) · [원자료](../pd15-v1/run.json) · [시간](../pd15-v1/timing.json). 고정된 장착에서 보정 전 단일 충격 640건 중 369건을 쌍으로 오인했다. 압축만 보정하면 445건으로 악화됐다. 반사만 제거하거나 둘을 함께 보정하면 0건이었다. 정상 2,560건에서 두 보정 모두 적용하면 오판 182→0건, 검토 1,914→3건이었다. 반사만 제거할 때 CPU 재판정 692건이 두 보정으로 103건이 됐다. 512건당 혼합 87.695 ms, 같은 보정의 고전 직접 비교 51.006 ms였다. 교정 계수 추정은 별도 0.1214 ms다. 교정 신호 생성은 합성이므로 실물 획득 비용은 모른다.
- [PD-16](../../docs/PD16.md) · [원자료](../pd16-v1/run.json) · [시간](../pd16-v1/timing.json). 16,386바이트 표와 32바이트 상태로 매 표본 나눗셈을 대체했다. ARM 에뮬레이터와 두 Python 구현에서 235,525표본이 일치했다. 24,576표본의 Python 보정만 측정하면 나눗셈 28.151 ms, 표 조회 9.678 ms, 표 생성 별도 0.370 ms였다. ARM은 보정 부분만 실행했고 실기기 시간과 전력을 측정하지 않았다.
- [PD-17](../../docs/PD17.md) · [원자료](../pd17-v1/run.json). 양 끝의 교정이 같아도 중간에만 장착 조건이 바뀌면 혼합 판독에서 정상 오판 61건과 단일 오확정 186건이 발생했다. 음수 잔차 검사 후에도 각각 26건과 17건이 남았다. 정상 누락 56건, 중복 141건도 남았다.
- [PD-18](../../docs/PD18.md) · [원자료](run.json) · [시간](timing.json). 새 시드와 다른 전환 위치에서 아래 결과를 얻었다. 각 행은 정상 입력 2,560건, 별도 단일 입력 640건이다. 오판과 보류는 출력 행 기준이며 누락·중복이 있으면 입력 건수와 합이 다를 수 있다.

|장착 조건과 방법|정상 누락 / 중복|정상 오판|정상 검토|단일 오확정|
|---|---:|---:|---:|---:|
|고정, 복수 교정과 경계 보류|0 / 0|0|1|0|
|등록 조건 전환, 단일 교정|50 / 142|20|1,210|12|
|등록 조건 전환, 복수 교정|0 / 0|1|26|3|
|등록 조건 전환, 복수 교정과 경계 보류|0 / 0|0|91|0|
|미등록 조건 전환, 복수 교정|0 / 0|2|1,328|5|
|미등록 조건 전환, 복수 교정과 경계 보류|0 / 0|0|1,383|0|

혼합과 고전 직접 비교가 표의 모든 지표에서 같았다. 등록 조건 전환 시에도 검토 3.55%로 목표 1%에 미달했다. 미등록 조건에서는 절반 이상을 보류했다. 속도는 경로당 한 번씩 다섯 시드를 측정해 변동이 크다. 등록 조건 전환에서 혼합 판독의 단일 교정 47.59 ms가 복수 교정과 경계 보류로 104.29 ms가 됐다. 다섯 번의 필터 계산을 줄이는 것이 다음 과제다. 고전 방식보다 물리 경로가 우수하다는 증거는 없다.

## 재현

PD-16은 Zig 0.13.0, Unicorn 2.1.4, pyelftools 0.32를 추가로 사용한다. 재현은 원자료 판정을 비교하며 실행 시간은 다시 측정한다.

```powershell
python -m unittest discover -s tests -q
python -m src.reflection --replay reports/pd15-v1
zig cc -target thumb-freestanding-eabi -mcpu=cortex_m4 -ffreestanding -fno-stack-protector -nostdlib -Oz -DPI_FIXED -std=c11 -Wall -Wextra -Werror -T src/embedded/arm_test.ld src/embedded/echo.c src/embedded/echo_test.c -o ../pd16.elf
python -m src.arm_echo ../pd16.elf --replay reports/pd16-v1
python -m src.drift --replay reports/pd17-v1
python -m src.mount --replay reports/pd18-v1
```
