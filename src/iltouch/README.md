# IL TOUCH 1.0.1 · 오프라인 로봇 촉각 신호 검토

Windows의 Chrome·Edge에서 센서 CSV 또는 합성 연습을 열어 두 판독기의 오류, 결정 지연, 버퍼와 추정 에너지를 비교한다. 장비에 출력을 보내지 않는다. 이 디렉터리의 원본 HTML은 개발용이다. 구매용 단일 파일은 아래 빌드로 만든다.

[제품 범위와 99만 원 가설](../../docs/TOUCH_PRODUCT.md) · [설계 추적](../../docs/IL_TOUCH.md) · [구매자 경로 검수](../../reports/touch-release/README.md) · [공개 데이터 출처·변경](../../tests/data/touch/README.md)

## 확인할 세 가지

1. 기본 32건에서 184 µs 신호를 A는 추가로 검출하고 B는 보류한다. 해당 기록의 판정 근거를 열어 CPU가 212.25 µs에 끝난 것을 확인한다. 전체는 16/32 대 18/32다. 내장 대조 쌍의 파형은 같고 정답은 다르다.
2. 구간 분류에서 실측 교차검증을 실행한다. 선형 판별의 전체 평균 재현율 55.71%와 세 번째 묶음 72.79%를 구분한다. slip 행, release 열의 54건은 실제 미끄럼을 해제로 읽은 구간이다. 숫자를 눌러 채널과 원래 측정값을 살핀다.
3. 일괄 검토에서 예제 3개를 연다. 96기록의 파일별 개선과 악화, 추정 비용 및 보류 이유가 나온다. 식별자를 뺀 보고서에도 수치가 남는다. 전체 ZIP에는 신호와 검토 메모가 포함된다.

## 빌드와 재검사

Python 3.11 표준 라이브러리만으로 앱을 묶을 수 있다. 데이터 파일의 지문이 맞아야 한다. 저장소 루트에서 출력 위치를 별도의 빈 폴더로 지정한다. 개발 환경은 [검수 기록](../../reports/touch-release/README.md)에 있다. 배포본 사용자는 빌드 도구가 필요 없다.

~~~powershell
python src/iltouch/build.py "D:/touch-dev"
node tests/touch_core.cjs
node tests/touch_stress.cjs
python tests/touch_physics.py
python tests/touch_measure.py
python tests/touch_public.py
python tests/touch_browser.py "D:/touch-dev/IL-TOUCH.html" "D:/touch-dev/chrome" --channel chrome --full
~~~

전체 키트에는 Windows .NET Framework C# 컴파일러, 로컬 Chrome, Playwright, PyMuPDF, pypdf가 필요하다. 설치기는 사용자별 복사·제거 방식이다. 격리 폴더에서 앱 지문·바로가기·충돌 중단·프로젝트 보존을 자동 검사한다. 서명하지 않았으며 조직에서 차단하면 독립 HTML을 사용한다.

~~~powershell
$out = "D:/touch-build/IL-TOUCH-1.0.1"
& ./src/iltouch/package.ps1 -OutDir $out
python src/iltouch/release.py $out "D:/touch-build-work/guide"
$zip = "D:/touch-build/IL-TOUCH-1.0.1.zip"
python tests/touch_release.py $zip "D:/touch-build-work/chrome" --channel chrome
python tests/touch_release.py $zip "D:/touch-build-work/edge" --channel msedge
python tests/touch_workflow.py "$out/IL-TOUCH.html" "D:/touch-build-work/repeat"
~~~

빌드 시각과 로컬 브라우저에 따라 설치기와 인쇄 PDF, 안내서의 예시 화면은 달라질 수 있다. 저장소의 소스로 만든 앱 HTML, 사건별 수치, 지문을 각각 대조한다. `release.py`는 원본 파일을 덮어쓰지 않도록 앱과 설치기만 있는 전용 폴더를 받는다. ZIP의 SHA-256은 함께 생성한다.

## 입력 계약

|자료|열과 단위|한도·거부 조건|
|---|---|---|
|표준 신호|`record_id,t_us,channel,value,unit`, µs, nm·mm/s·N·mV·count|파일당 32 MiB, 2,000기록과 50만 표본. 기록당 한 채널 8표본 이상, 파일 내 단위 통일, 등간격|
|장비 양식|헤더가 있는 CSV·세미콜론·탭 구분 파일. 기록 ID, 시각 또는 간격, 배율, 측정 열 지정|µs·ms·s를 변환한다. 단위가 맞지 않으면 원본과 교정값을 먼저 확인한다|
|정답|`record_id,event_id,onset_us,kind`. 직접 충격 direct, 반사 echo, 미끄럼 slip, 사건 없음 none|none은 시각 빈칸. 정답 ID가 빠진 기록은 미채점. 물리적 근거가 없는 자동 보간 없음|
|고정 구간|`window_id,group_id,split,label,t_us,s1,...`. train/test 또는 fold1~fold10|1~16채널, 8~4,096표본, 최대 5,000구간·50만 행·200만 채널값. 한 파일의 전체 구간은 같은 길이·간격|
|일괄|같은 단위와 판독기의 프로젝트, 또는 `part.csv`와 선택적 `part.events.csv`|최대 60시험·64 MiB·200만 표본. 프로젝트별 측정 조건을 보존한다. 다른 표본 간격·중복은 보류 처리|
|품목|`id,mass_kg,mu,area_mm2,limit_kPa,acc_m_s2`|IL GRIP 한 행을 참고용으로 남긴다. 센서 시계열을 추정하지 않는다|

UTF-8 한 줄 한 행, 소수점은 마침표다. 신호 ID는 문자·숫자·밑줄로 시작하고 내부 공백과 `_.()-`를 허용한다. 표준 신호·정답 80자, 구간 ID·열 이름·분류명 48자 이내다. 프로젝트는 최대 64 MiB다. 정답 시각 오차와 대역폭을 모르면 검출 시각과 비용만 보고 점수는 보류한다. 포화 한계를 비우면 관측 포화 유무를 확정할 수 없다. 입력 SHA는 UTF-8 BOM을 뺀 텍스트 기준이고 ZIP 지문은 파일 바이트 기준이다. 저장한 데이터와 원본 파일은 함께 보관한다.

## 모듈과 검증 경계

- `physics.js`가 대칭·반대칭 감쇠 진동과 측정 필터를 함께 전파하거나 1 ms 하강 속도를 만든다. `reader.js`는 정답·이름을 받지 않는다. `study.js`는 사건 대응, 오류와 CPU·버퍼 장부를 집계한다. [TOUCH01](../../reports/touch01/README.md).
- `io.js`·`archive.js`는 CSV·JSON·ZIP을 다룬다. CSV 재저장 시 표본 시각 정밀도를 유지한다. 크기 초과 시 기록 단위로 나누고 단일 기록의 식별자가 너무 길면 짧은 ID 매핑을 `identifiers.csv`에 남긴다.
- `analysis.js`·`measure.js`는 문턱 탐색, 45조건 비교, 구간 계측과 스펙트럼을 담당한다. `retest.js`·`batch.js`는 고정한 판독 설정으로 다른 기록을 검사한다. [TOUCH03](../../reports/touch03/README.md).
- `windows.js`·`classifier.js`는 분리된 구간의 교차검증, 저장한 모형 재사용, 혼동행렬과 채널별 원값 조회를 담당한다. RMS, 파형 중심, 수축 선형 판별을 같은 분할에서 비교한다. 정확히 일치하는 신호 및 그룹만 중복으로 판별한다. [TOUCH02](../../reports/touch02/README.md).
- `app.js`가 로컬 작업 스레드의 실행과 취소를 제어한다. `report.js`, `handbook.py` 및 `release.py`가 같은 실행본에서 보고서·증거·설명서를 만든다. 계정, 구독, 외부 추론 서비스는 사용하지 않는다.

이 앱은 설계 검토 보조 도구다. 온라인 미끄럼 검출 정확도, 자동 제어, 사고 예방, 보드 전력 또는 새로운 기기의 성능을 보증하지 않는다.
