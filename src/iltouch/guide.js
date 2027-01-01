"use strict";
((U, T) => {
  const { $, q, tr, esc, fmt, table, btn, tag, modal, bind } = U;
  const content = [
    [
      "첫 검토를 마치는 순서|First review",
      "처음에는 150 µs 간격으로 두 번 닿은 가상 물체를 봅니다. 첫 압력 펄스는 60 µs, 반사는 176 µs, 두 번째 직접 충격은 210 µs입니다. 관측은 한 지점의 변위뿐입니다. 기본 입력은 교육용 합성 자료입니다.|Start with a synthetic two-impact record, 150 µs apart. The first contact starts at 60 µs, the reflection at 176 µs and the second contact at 210 µs. Only displacement at one lobe is observed. The example is synthetic.",
      "첫 기록에서 184 µs를 살펴보세요. A가 추가 검출한 신호를 B는 보류합니다. 이 기록의 판정 근거를 열면 검사를 시작한 시각과 CPU가 결정을 끝낸 시각이 따로 나옵니다. 행을 누르면 그 시점으로 이동합니다.|Inspect 184 µs in the first record. A adds an alarm while B holds. Inspect events separates the initial trigger from the completed CPU decision. Select a row to inspect that moment.",
      "다음 기록 echo-1에는 재접촉 없이 반사만 있습니다. 전체 기록의 필터에서 오경보를 찾으세요. twinD-1과 twinE-1은 서로 다른 원인에 같은 파형을 준 대조 쌍입니다. 이 채널만 쓰는 판독기는 두 기록을 모두 맞힐 수 없습니다.|In echo-1 there is one contact followed by an echo. Filter for extra alarms. The controls twinD-1 and twinE-1 have identical waveforms with different causes. No reader of this channel alone can be exact on both.",
      "조건을 바꾸고 다시 분석을 누르세요. 변경 표시가 있는 동안에는 이전 결과입니다. 검토 메모에 판단과 다음 실험을 적고 저장하세요. 동료에게는 보고서 PDF와 전체 검토 자료 ZIP을 건네세요.|Change settings and analyze. Results stay at their previous values while edits are pending. Write a conclusion and next test under Review notes. Save a project. Share a report PDF and the review package when authorized.",
    ],
    [
      "관찰창과 시간축|Working with the scope",
      "위쪽 선은 센서가 읽은 값입니다. 센서가 같으면 A와 B가 겹칩니다. 아래쪽은 전처리한 값을 각 검사 시작선으로 나눈 점수입니다. 1×가 검사 시작점입니다. 직접 충격·반사 시각은 판독에 넣지 않습니다.|The upper line is the observed channel. A and B coincide when the sensor is shared. The lower plot divides each processed signal by its trigger. The dashed 1× line starts a check. Reference times are excluded from readout.",
      "점은 검출, 빈 사각형은 보류, ×는 기각입니다. 가로 막대 오른쪽 끝이 처리 완료 시각입니다. 막대가 화면 밖으로 나가면 축소하거나 판정 근거 표를 보세요. 과거로 표시한 시작 시각과 계산 완료 시각을 혼동하지 마세요.|Dots indicate hits, open squares indicate holds and crosses are rejections. Each horizontal bar ends at the completed decision. Zoom out or inspect events when a bar ends off screen. The reported onset can precede completion.",
      "누르면 커서가 이동합니다. 끌면 구간을 확대합니다. Shift를 누른 채 끌면 좌우로 이동합니다. 휠과 위아래 키는 확대·축소, 좌우 키는 한 표본씩 이동합니다. Shift와 좌우 키는 열 표본씩 이동합니다. 두 번 누르면 시작 보기로 돌아옵니다. Esc로 큰 화면을 닫습니다.|Click to place the cursor. Drag to zoom. Shift-drag to pan. Use the wheel or up/down keys to zoom. Arrow keys move one sample, Shift moves ten. Double-click to restore the initial view. Escape exits expanded mode.",
      "재생은 표시용 시간 탐색입니다. 결과는 분석 시 이미 계산됩니다. 브라우저의 재생 속도는 장치의 실제 지연을 나타내지 않습니다.|Playback moves a cursor over already computed data. Its speed is independent of device latency.",
    ],
    [
      "내 센서 기록으로 검토|Bring your own observations",
      "UTF-8 관측 CSV는 기록당 한 채널과 8개 이상의 등간격 표본을 사용합니다. 한 파일의 단위를 nm, mm/s, N, mV, count 중 하나로 통일하세요. 속도만 미끄럼으로 분류합니다. 힘·전압·계수에는 초기 문턱을 지정하세요. 열 이름과 순서는 아래와 같습니다. 시간은 µs입니다.|Use UTF-8 with one channel per record, at least eight uniformly spaced samples and one unit per file (nm, mm/s, N, mV or count). Only velocity uses slip timing. Enter an initial level for force, voltage or counts. Use this column order. Times are in µs.",
      "#record_id,t_us,channel,value,unit\npart-1,0,x1,0.003,nm\npart-1,1,x1,0.001,nm\n…",
      "자체 장비 양식은 열 지정을 켜고 시간과 측정값 열, 시간 단위, 배율을 정하세요. 헤더가 필요합니다. 변위 µm는 1000을 곱해 nm로 바꿉니다. 전압·가속도에는 독립 교정이 필요합니다. 임의 배율로 변위라고 가정하지 마세요.|For an instrument export, enable column mapping. Select time and value columns, units and scale. A header is required. Multiply µm by 1000 to obtain nm. Voltage or acceleration requires independent calibration. Do not label arbitrary readings as displacement.",
      "기록 ID에는 문자·숫자·밑줄로 시작하는 80자 이내 이름을 사용하세요. 한 파일은 32 MiB, 표본 50만 개와 기록 2,000개가 한도입니다. 중복 시각, 역순, 결측, 한 기록 안의 여러 채널은 중단합니다. 악성 수식으로 해석될 수 있는 ID는 허용하지 않습니다.|Use IDs up to 80 characters starting with a letter, number or underscore. Limit each input to 32 MiB, 500,000 samples and 2,000 records. Duplicate or reversed times, missing values and multiple channels per record are rejected. Formula-like identifiers are blocked.",
    ],
    [
      "정답과 측정 조건|References and measurement limits",
      "기준 카메라나 별도 장치로 확인한 시작 시각을 별도 CSV에 적습니다. 각 기록의 정답은 빠짐없이 넣으세요. direct와 slip은 검출 대상입니다. echo는 현상을 설명하는 참고 시각입니다. 사건이 전혀 없는 기록은 none으로 명시하고 시각을 비웁니다. 파일에 없는 ID는 미채점입니다.|Enter independently confirmed onsets in a separate CSV. Include all target events for each labelled record. Direct and slip are targets. Echo is explanatory. For a known empty record enter none with an empty time. Missing IDs remain unscored.",
      "#record_id,event_id,onset_us,kind\npart-1,e1,60,direct\npart-1,e2,176,echo\npart-1,e3,210,direct\npart-2,zero,,none",
      "대역폭은 Hz, 기준 시각의 불확실성은 µs입니다. 표본 간격과 불확실성의 합이 허용차보다 크거나 대역폭이 표본 주파수의 절반을 넘으면 채점을 보류합니다. 포화 한계는 원점 기준 양방향 크기입니다. 한계를 모르면 포화를 판별할 수 없습니다.|Specify bandwidth in Hz and onset uncertainty in µs. Scoring is withheld if interval plus uncertainty exceeds tolerance or bandwidth exceeds half the sample rate. Clip limit is a symmetric magnitude. Without it clipping cannot be identified.",
      "신호 CSV를 먼저 연 뒤 정답 및 측정 조건에서 나중에 정답을 추가할 수 있습니다. 새 파일은 전체 정답을 교체합니다. 영점 표본은 신호가 오기 전 구간만 고르세요. 그만큼의 초기 표본에는 검출을 수행하지 않습니다.|Import observations first and attach references later under Reference & sensor. A file replaces the entire reference set. Baseline samples must precede the stimulus. They are excluded from detection.",
    ],
    [
      "물리 모형의 경계|Sensor model and limits",
      "충격 시험은 질량이 같은 두 영역을 탄성으로 결합합니다. 대칭·반대칭 강성은 k와 k+2kc입니다. 관측은 한 영역뿐입니다. 같은 쪽 반사 0%는 반대편, 100%는 직접 충격과 같은 위치입니다. 두 센서를 쓰면 외력·난수 조건을 공유합니다. 판독기만 비교할 때는 같은 관측을 사용하세요.|The impact model couples equal masses. Symmetric and antisymmetric stiffnesses are k and k+2kc. Only one lobe is observed. A 0% echo excites the opposite lobe and 100% excites the direct lobe. Sensors share excitation and random inputs. Compare readers on a shared observation.",
      "기본 조건은 유한한 폭의 사인제곱 힘, 열평형 잡음, 1차 측정 필터, 부가 잡음, 포화와 양자화를 포함합니다. 첫 반복은 기준 크기입니다. 이후에는 힘과 둘째 비율을 각각 최대 ±20% 바꿉니다. 과부하와 동일 신호 쌍은 한계 시험입니다. 실제 발생 빈도를 뜻하지 않습니다.|Finite sine-squared force pulses pass through thermal motion, a first-order measurement filter, read noise, clipping and quantization. Repeat one uses nominal amplitude. Further repeats vary first force and second ratio by up to ±20% each. Overload and twin cases deliberately test limits. Case proportions are artificial.",
      "미끄럼은 1 ms 간격의 별도 시험입니다. 수직으로 든 물체의 마찰 부족에 따른 하강 속도를 적분합니다. 잡음과 지연이 섞인 속도만 판독합니다. 정지·순간 잡음 대조는 정지 마찰을 충분히 부여하고 한계 부근은 중력의 99.8%를 지지합니다. 충격 예측이나 집게 제어에는 사용하지 않습니다.|Slip is a separate 1 ms experiment. Integrate downward motion under a friction deficit against gravity and observe noisy filtered velocity. Rest and spike controls enforce sufficient friction. Near-limit friction supports 99.8% of weight. This is not a gripper control loop.",
    ],
    [
      "판독 조건과 채점|Decision and scoring rules",
      "문턱은 현재 표본, 평균은 최근 네 표본을 봅니다. 2단은 두 표본 평균이 설정 문턱의 55%에 도달하면 시작합니다. 세 표본 뒤 명확한 경우를 정하고, 그 외에는 여덟 표본까지 기다려 최대 64표본의 배경과 대조합니다. 신호가 경계에 걸리거나 끝나면 보류할 수 있습니다.|Level uses the current value. Mean uses four samples. Two-stage triggers when a two-point mean reaches 55% of threshold. Clear cases resolve after three more samples. Others wait for eight and use up to 64 samples including background. Marginal or truncated cases can be held.",
      "연속 표본 조건을 만족하면 처음 넘은 시각을 검출 시각으로 기록합니다. 재검출 대기는 그때부터입니다. 검사 시작선의 45% 이하로 한 번 내려와야 다시 준비합니다. 보류·기각도 처리 비용을 냅니다.|After debounce, the onset is assigned to the first crossing. Holdoff begins there. The signal must drop to 45% of trigger or lower to rearm. Holds and rejections also incur processing costs.",
      "시각순으로 허용차 안의 가장 이른 미사용 검출과 정답을 대응합니다. 기한은 첫 충격 또는 각 미끄럼 시작에서 계산합니다. 누락 합계에는 기한 초과가 들어갑니다. 하나라도 보류·포화·오경보·누락이 있으면 그 기록은 완전 일치가 아닙니다. p95는 기한 내 대응한 사건만 사용합니다.|Match the earliest unused trigger in tolerance, in time order. Deadlines run from the first impact or each slip onset. Miss totals include late decisions. A hold, clipped sample, extra alarm or missed target prevents an exact record. P95 covers only on-time matches.",
      "우선 사례는 B에서 누락 5점, 오경보 3점, 보류 2점, 포화 1점으로 고르고 동점이면 A를 봅니다. 문턱 탐색은 총 오류와 보류를 최소화하는 별도 기준입니다. 탐색값을 정한 뒤 다른 기록을 가져올 때 현재 설정 유지를 선택하세요. 반복 실험을 섞지 말고 별도 데이터에서 비교하세요.|Priority scores B with five points per missed or late target, three per extra, two per hold and one for clipping. A breaks ties. Scans separately minimize total errors and holds. After selecting a threshold, reuse those settings on a fresh recording. Keep related trials together.",
    ],
    [
      "비용을 읽는 법|Understanding energy",
      "각 기록에서 센서와 신호 조절은 처리 종료까지 유지합니다. 표본당 변환, 읽기·쓰기, 상시 연산과 CPU 주기는 pJ 단가를 곱합니다. 기상 시간과 에너지는 별도입니다. 처리 중 겹친 호출은 기상을 공유합니다. 기록 사이 휴지기는 추정하지 않습니다.|Sensor and conditioning run through the modeled window. Conversion, buffer access, front-end operations and CPU cycles use pJ unit rates. Wake delay and energy are separate. Overlapping requests share a wake. Inter-record gaps are outside the model.",
      "단순 문턱은 과거 표본을 저장하지 않습니다. 평균은 4표본, 2단은 64표본을 보관합니다. 처리 대기 중 덮어쓰기를 막기 위해 미완료 호출마다 32비트 표본 1개, 2단은 최대 68개를 추가 예약합니다. 비용표는 µJ, 평균 전력은 µW, 시각은 µs 기준입니다. 1 µJ는 100만 pJ입니다. 교정은 주기로 나누어 배분합니다. B 추가 전력에는 교체 센서나 보조 회로의 증가분을 반영하세요. 손익분기는 기상 시간을 고정하고 두 총비용이 같아지는 비음수 기상비입니다.|Level needs no history, mean stores four samples and two-stage stores 64. Each pending job reserves one extra 32-bit value or 68 for two-stage to avoid overwrites while waking. Energy is in µJ, power in µW and time in µs. One µJ is one million pJ. Calibration is amortized over its period. Use B overhead for additional sensor or circuit demand. Break-even means a non-negative per-wake energy that equalizes totals at fixed timing.",
      "시간과 에너지 단가는 가정값입니다. 실제 보드의 점유율, 대기열 및 메모리 대역폭, 통신, 센서 초기화와 주변 회로를 확인하기 전에는 장치의 전력과 지연을 단정할 수 없습니다.|Rates are illustrative. Verify measured board utilization, queues, memory bandwidth, communications, sensor startup and peripherals before drawing hardware conclusions.",
    ],
    [
      "구간 계측과 검증|Measurements and verification",
      "구간 계측에서 두 기록을 첫 표본 기준으로 맞춰 보세요. 단위와 표본 간격이 같은 공통 구간에서 비교합니다. 표본 시각을 임의로 보정하지 않습니다. N 또는 mm/s이면 원 신호를 사다리꼴로 적분합니다. 바이어스와 영점은 따로 검토하세요.|Use Measure to overlay signals from their first samples at the same interval. No time warping is applied. Force and velocity integrals use raw trapezoidal integration. Review offsets and bias separately.",
      "스펙트럼은 구간 평균을 뺀 뒤 Hann 창을 적용하고 다음 2의 거듭제곱까지 0으로 채웁니다. 원 구간 주파수 간격은 표본 주파수를 실제 표본 수로 나눈 값입니다. 최대 성분으로 신호의 원인이나 고유주파수를 단정하지 마세요.|The spectrum subtracts the window mean and applies Hann weighting, padding to the next power of two. Native bin spacing uses the original sample count. The peak alone cannot identify a cause or resonance.",
      "문턱 탐색에서 우선 기준을 바꿔 보세요. 악화된 후보 제외를 켜면 A보다 완전 일치가 적거나 누락·오경보·보류·초과·포화가 늘어난 후보를 숨깁니다. 이 조건에 맞는 후보가 없을 수도 있습니다.|Choose a priority in Threshold scan. Exclude regressions hides candidates with fewer exact records or more misses, extras, holds, late decisions or clipping than A. The list may be empty.",
      "별도 기록 검증에서 다른 실험의 프로젝트를 불러오세요. 판독 조건은 동일하게 적용합니다. 중복은 ID와 시각을 빼고 값의 배열만으로 비교합니다. 재시험 ZIP에는 양쪽 데이터가 들어갑니다. 일반 프로젝트에는 현재 검토만 저장됩니다.|Retest on another project with the same reader settings. Duplicate checks compare value arrays, ignoring identifiers and timestamps. The retest ZIP contains both inputs. A normal project stores only the current study.",
    ],
    [
      "여러 시험의 일괄 검토|Batch review",
      "일괄 검토 탭에서 예제 3개 실행을 누르세요. 합성 충격은 같은 쪽 반사 비율 0·50·100%, 미끄럼은 잡음 3·8·16 조건입니다. 각각 다른 시드를 씁니다. 합성 충격에는 포화와 동일 신호 쌍이 의도적으로 들어 있어 기본 예제가 모두 보류됩니다.|In Batch review select Run 3 examples. Impact uses 0, 50 and 100% same-side echoes. Slip uses noise 3, 8 and 16. Each uses a different seed. Synthetic impact includes overload and indistinguishable pairs, so the default examples are all held.",
      "현재 검토의 판독기, 영점, 허용차, 기한과 비용을 고정합니다. 같은 단위의 프로젝트 JSON 또는 표준 CSV를 복수 선택하세요. box.csv에 대한 정답은 box.events.csv입니다. 연관 없는 정답 파일이나 같은 이름의 파일은 따로 처리하세요. 최대 60건, 총 64 MiB, 200만 표본입니다.|Current readers, baseline, tolerance, deadline and costs are fixed. Select saved projects or standard CSVs of the same unit. Pair box.csv with box.events.csv. Remove unmatched references and duplicate filenames. Limits are 60 studies, 64 MiB and two million samples total.",
      "관측 CSV에는 공통 측정 조건을 입력하세요. 단위나 교정이 다르면 각각 프로젝트로 저장한 뒤 비교하세요. 선택 상한은 파일별 B에 적용합니다. 누락은 기한 초과를 포함합니다. 개선·악화는 채점 가능한 기록에서 완전 일치 여부가 바뀐 개수입니다.|Enter common metadata for raw CSVs. Save separate projects for distinct calibration. Optional limits apply to B in each file. Misses include late responses. Gains and losses count changes in exact-match status for scored records.",
      "식별자 제외 보고서는 파일명과 기록 ID를 뺍니다. 수치는 그대로이므로 공유 범위를 확인하세요. 전체 자료 ZIP에는 정상 입력의 프로젝트와 메모가 포함됩니다. files.csv에서 우선 점검할 프로젝트를 찾아 열고 원본 파일은 별도 보관하세요.|The limited report omits file names and record IDs but retains measurements. Verify sharing permissions. The full ZIP includes projects and notes for valid inputs. Use files.csv to find the priority project. Keep originals separately.",
    ],
    [
      "여러 채널의 구간 분류|Multichannel classification",
      "구간 분류 → 실측 교차검증 → 선형 판별 순서로 엽니다. slip 행에서 release 열을 누르세요. 잘못 읽은 구간만 골라 볼 수 있습니다. 파형은 각 채널의 평균을 뺀 값입니다. 눌러서 원래 값을 읽고 방향키로 이동하세요.|Go to Classify windows, Measured cross-validation and Linear discriminant. Select the slip row and release column to examine those mistakes. The chart removes channel means. Click for raw values and use arrow keys.",
      "#window_id,group_id,split,label,t_us,s1,s2\nw1,g1,train,contact,0,0.1,0.4\nw1,g1,train,contact,500,0.2,0.3",
      "같은 실험이나 물체에서 나온 구간은 하나의 group_id로 묶어 주세요. split에 train과 test를 쓰거나, 모든 구간에 fold1부터 최대 fold10까지 묶음을 직접 배정하세요. 두 방식을 섞지 마세요. 신호가 정확히 같거나 그룹이 양쪽에 겹치면 분석을 멈춥니다. 비슷한 파형과 잘못된 그룹은 별도 확인이 필요합니다.|Use one group_id per trial or object. Choose train and test or assign all windows to holdout blocks fold1 through fold10. Do not mix formats. Shared groups and identical signals across splits are blocked. Check near duplicates and group identity yourself.",
      "학습 때는 각 종류를 2구간 이상 씁니다. 정답이 없는 새 기록은 저장한 모형과 label이 빈 test 파일을 함께 여세요. 창을 닫아도 현재 탭에는 결과가 남습니다. 분석 ZIP으로 따로 저장하고 메모리 비우기로 지우세요. 이 기능은 이미 잘라 놓은 구간에만 적용하며 실시간 반응시간을 재지 않습니다.|Use at least two training windows per class. For blind inference load a saved model and a test file with blank labels. The current tab retains results when the dialog closes. Export ZIP separately, then choose Clear data. Windows are preselected. Online response time is unmeasured.",
    ],
    [
      "저장·복구·공유|Save, restore and share",
      "Ctrl+S는 프로젝트 JSON, Ctrl+O는 열기, Ctrl+P는 보고서입니다. 원본 파일과 프로젝트를 구분해 보관하세요. 자동 저장은 없습니다. 같은 버전에서 열면 SHA-256으로 내용을 대조하고 다시 계산합니다. 지문은 작성자 신원을 인증하지 않습니다.|Ctrl+S saves project JSON, Ctrl+O opens and Ctrl+P prepares the report. Retain originals separately. There is no autosave. Reopen with the same version to check SHA-256 and recompute. A checksum does not certify authorship.",
      "전체 ZIP에 프로젝트, 정규화한 관측값, 정답이 있는 경우 그 시각, 판정 사건표와 비용 명세가 들어갑니다. PDF는 보고서에서 별도로 저장하세요. 시드·입력 조건 및 계산 가정이 남습니다. 임의의 외부 CSV가 실측이라는 보장은 없습니다.|The review ZIP contains project, normalized observations, available references, decisions and costs. Save a PDF separately. Keep acquisition details and assumptions. CSV origin must be verified independently.",
      "이 도구는 오프라인 설계 검토용입니다. 실기 제어나 인증에 쓰지 마세요. 외부 자료 공유 전에는 공개 권한을 확인하세요. 문제가 생기면 엔진 자가검사 결과, 브라우저 버전, 민감정보를 제거한 재현 절차를 판매처에 전달하세요.|Offline design review only. Do not use for device control or certification. Obtain permission before sharing data. For support, send self-check results, browser version and redacted reproduction steps to your seller.",
    ],
  ];
  function manual() {
    return content
      .map(
        ([title, ...parts], i) =>
          `<section class="chapter"><div class="over">IL TOUCH　/　${String(i + 1).padStart(2, "0")}</div><h3>${tr(title)}</h3>${parts.map((s) => (s.startsWith("#") ? `<pre>${esc(s.slice(1))}</pre>` : `<p>${esc(tr(s))}</p>`)).join("")}</section>`,
      )
      .join("");
  }
  function guide() {
    modal(
      tr("이용자 설명서|User guide") + "　·　" + T.ENGINE,
      `<div class="guide">${manual()}</div>`,
      btn("done", "닫기|Close") +
        btn("sampleZip", "연습 파일 ZIP|Practice ZIP", "black", "down"),
      true,
    );
    bind(
      "sampleZip",
      () =>
        U.download(
          "IL-TOUCH-sample.zip",
          T.zip(U.templates()),
          "application/zip",
        ),
      false,
    );
  }
  async function selfCheck() {
    const cases = [],
      c = T.sample(),
      s = T.study(c),
      z = T.study(T.sample("slip"));
    const check = (name, ok) =>
      cases.push([
        tr(name),
        ok ? tag(tr("통과|Pass"), "ok") : tag(tr("확인 필요|Check"), "bad"),
      ]);
    check(
      "기본 충격 32기록|32 impact records",
      s.list.length === 32 && s.a.exact === 16 && s.b.exact === 18,
    );
    check(
      "미끄럼 20기록|20 slip records",
      z.list.length === 20 && z.a.exact === 11 && z.b.exact === 16,
    );
    check(
      "원인이 달라도 같은 신호에는 같은 판정|Identical evidence, identical decisions",
      s.list[6].ta.values.every((v, i) => v === s.list[7].ta.values[i]) &&
        JSON.stringify(s.list[6].b.hits) === JSON.stringify(s.list[7].b.hits),
    );
    check(
      "트리거보다 늦은 판단|Decision order",
      s.list.every((r) =>
        [r.a, r.b].every((x) =>
          x.hits.every((h) => h.decision >= h.ready && h.ready >= h.at),
        ),
      ),
    );
    check(
      "기상 수와 비용|Wake counts and energy",
      s.a.stats.wakes === 56 && Math.abs(s.a.costs.wake - 28) < 1e-10,
    );
    check(
      "정답 없는 CSV 미채점|Blind data unscored",
      T.study({ ...c, ...T.toData(T.tracesCSV(s)) }).a.rate === null,
    );
    check(
      "프로젝트 복구|Project recovery",
      (
        await T.restore(
          await T.save(c, {
            lang: "ko",
            start: 1,
            end: 160,
            cursor: 30,
            index: 0,
          }),
        )
      ).config.source.seed === 7,
    );
    const w = await T.windows(U.windowDemo());
    check(
      "2채널 구간 학습과 재평가|Two-channel window replay",
      w.test.length === 12 &&
        w.summaries.every((v) => v.total === 12) &&
        (await T.loadModel(await T.manifest(w.p))).seen.length === 18,
    );
    modal(
      tr("엔진 자가검사|Self-check") + "　·　" + T.ENGINE,
      table([tr("항목|Test"), tr("결과|Result")], cases) +
        `<p class="sub">${tr("내장 예제의 회귀 검사입니다. 장비 교정과 별개입니다.|Regression checks on built-in examples. Hardware calibration remains separate.")}</p>`,
    );
  }
  Object.assign(U, { guide, manual, selfCheck });
})(globalThis.TouchUI, globalThis.ILTouch);
