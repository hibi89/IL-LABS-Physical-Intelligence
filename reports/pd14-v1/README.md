# 연속 진동 판정과 현장 학습 실행기

무료 로컬 CPU에서 합성 진동으로 검증했다. 센서, 실제 축전기와 전류 판독기, 실시간 전력과 지연은 미검증이다. 정상 입력에서 검토가 남았으므로 시제품 통과 조건은 충족하지 못했다.

## 독립 실행

Python 3.11과 NumPy 2.3.5가 있는 저장소 루트에서 아래 명령을 실행한다. 네트워크 연결이 필요 없다. 새 폴더에 시험용 파형, 정답, SQLite DB가 생긴다. 기존 폴더에는 쓰지 않는다.

```powershell
python -m src.field --demo ../field-example
python -m src.station ../field-example/field.db run sample ../field-example/1901-0.q12 --adaptive --limit 25
python -m src.station ../field-example/field.db run sample ../field-example/1901-0.q12 --adaptive
```

첫 호출에서 전체 입력의 지문과 모델을 고정한다. 다음 호출은 같은 파일에서 남은 구간을 처리하고 이전 결과를 포함한 JSON을 출력한다. 각 사건에는 시작과 끝, 판정 가능 시각 at, 최종값 final, 검토 이유 reason, CPU 재판정 여부 cpu가 있다. 확정 사건은 0~3으로 표시한다. 상위 비트는 긴 간격, 하위 비트는 첫 진폭이 더 큼을 뜻한다. -1은 검토다. 두 전압 경로는 volts와 pair, 전류 판독은 times와 race, 파형 복원은 errors와 recovered를 남긴다. 묶음 처리는 호출이 끝나야 반환한다.

새 DB로 학습과 복원을 직접 확인할 수 있다.

```powershell
python -m src.station ../field-example/new.db run fit ../field-example/1701-0.q12 --adaptive
python -m src.station ../field-example/new.db run check ../field-example/1702-0.q12 --adaptive
python -m src.station ../field-example/new.db train fit check ../field-example/1701.json ../field-example/1702.json
python -m src.station ../field-example/new.db restore 0
```

입력은 헤더 없는 리틀엔디언 부호 있는 16비트 정수, 4096이 1인 Q12다. 학습 JSON은 memory가 있는 사건의 시작 표본 번호 문자열을 확인된 0~3 정답에 연결한다. 겹침 복원 결과는 학습 자료에서 제외한다. 검증 파일은 별도로 준비한다. 같은 파일을 다른 이름으로 연 경우에도 학습과 검증을 겸할 수 없다. 모델 0은 두 전압으로 판단하며 학습용 전하를 수집한다. 모델 1부터는 가중합 판독이 다르거나 모호하면 CPU에 넘긴다. 학습은 PC상의 소프트웨어로 수행한다.

## 병목과 변경 근거

- [PD-12](../../docs/PD12.md) · [원자료](../pd12-v1/run.json) · [시간](../pd12-v1/timing.json). 넓은 봉우리에서 이전 방식은 2,560건을 모두 보류했다. 한 표본 뒤 최대점을 확인하니 68건으로 줄었다. 이 68건은 두 진동이 겹쳐 최대점 하나로 보였다. 처리 시간은 각 사건의 둘째 최대점에서 한 표본을 더 확인하고 15표본 동안 추가 최대점을 기다린다. 잘못된 학습은 검증에서 거절했다.
- [PD-13](../../docs/PD13.md) · [원자료](../pd13-v1/run.json) · [시간](../pd13-v1/timing.json). 새 정상 2,560건 중 68건이 겹쳤다. 합성 조건에 맞춘 CPU 파형 복원으로 66건을 확정했다. 시드 1802의 시작 표본 550, 4054는 파형 방향 차이가 기준 미만이라 보류했다. 단일 봉우리 640건은 모두 검토로 남겼다.
- [PD-14](../../docs/PD14.md) · [원자료](run.json) · [시간](timing.json). 별도의 새 정상 2,560건에서 2,557건 정답, 3건 검토, 오판 0건이었다. 정답 중 CPU 재판정은 105건이다. 손상 혼합 시험은 제거한 640건 모두 검토, 남은 정상 1,920건 중 2건 검토, 오판 0건이었다. 1번 판본에서 25표본 처리 후 추가 학습, 0번 복원, DB 재개를 거쳐도 판독값이 같았다. 0번에서 원래 학습을 반복한 3번의 계수는 1번과 일치했다. 이전 판본의 학습 행도 함께 복구한다.

### PD-13 새 정상 입력 512건당 CPU 모사 시간

|경로|중앙값 ms|5시드 검토 합계|
|---|---:|---:|
|기존 혼합 판독|133.803|68|
|파형 복원만 추가|110.243|2|
|전하 누적과 판독만 묶음 처리|36.493|68|
|두 변경 모두 적용|39.818|2|
|고전 직접 비교|21.301|68|
|고전 직접 비교와 파형 복원|29.915|2|

시드별 3회 중앙값의 중앙값이다. 파일과 DB를 제외했다. 동일 복원 조건에서 묶음 적용으로 시간이 줄었지만 직접 비교가 가장 빨랐다. 측정 순서와 PC 부하 영향을 받는다. PD-14에서 원본 파일 읽기, 지문, 동기화 저장과 결과 조회를 포함한 정상 중앙값은 74.07 ms였다. 최초 학습은 86.97 ms, 추가 학습은 139.04 ms로 각 한 번 측정했다. 계측 범위가 다른 두 실험의 차이를 저장 비용으로 간주하지 않는다.

## 재현

```powershell
python -m unittest discover -s tests -q
python -m src.wide --replay reports/pd12-v1
python -m src.sweep --replay reports/pd13-v1
python -m src.field --replay reports/pd14-v1
```

실험 코드는 각각 aa706bd, bb86541, e219dfe에서 고정했다. 재현은 보관된 판정과 검토 목록 등을 대조한다. 시간은 새로 측정한다. 합성기와 다른 진폭·폭·잔향에서는 단일 진동을 두 개로 오인할 수 있다. 실제 입력으로 검증하기 전까지 자동 작동에 사용하지 않는다.
