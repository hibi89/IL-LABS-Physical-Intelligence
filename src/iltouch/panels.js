"use strict";
((U, T) => {
  const {
    $,
    q,
    tr,
    esc,
    fmt,
    pct,
    tag,
    table,
    btn,
    svg,
    L,
    kind,
    status,
    modal,
    bind,
    stamp,
  } = U;
  const both = (fn) => ["a", "b"].map(fn).join("");
  const met = (s, name, fn) => [tr(name), fn(s.a), fn(s.b)];
  function why(row) {
    const { ta: t, a, b } = row,
      g = b.result;
    const ev = g.extras?.[0],
      miss = g.misses?.[0],
      h = b.hits.find((x) => x.state === "hold"),
      j = a.result.extras?.[0];
    const span = t.labels?.filter((x) => x.kind !== "echo") || [];
    let context = "";
    if (g.flags.length || a.result.flags.length) {
      const flags = [...new Set([...g.flags, ...a.result.flags])];
      context =
        flags
          .map((f) =>
            f === "clip"
              ? tr(
                  "포화 표본이 있어 크기 비교를 보류합니다.|Clipping limits amplitude comparison.",
                )
              : L(f),
          )
          .join(" · ") + " ";
    }
    if (!g.graded)
      return (
        context +
        (t.labels
          ? tr(
              "측정 조건을 확인한 뒤 채점하세요.|Check instrument settings before scoring.",
            )
          : tr(
              "정답이 없어 검출만 표시합니다. 독립 기준 시각을 추가하면 오류를 추적할 수 있습니다.|No references. Only detections are shown. Add independent timings to assess errors.",
            ))
      );
    if (t.type?.startsWith("twin"))
      return (
        context +
        tr(
          "재접촉과 반사가 같은 힘 이력을 만든 대조 쌍입니다. 한 지점의 파형만으로 두 원인을 구분할 수 없습니다.|The two causes have identical force histories. This single channel cannot distinguish them.",
        )
      );
    if (g.late)
      return (
        context +
        tr(
          "B의 검출 시각은 허용차 안이지만 처리가 기한을 넘었습니다. 기상 시간과 처리 대기를 확인하세요.|B triggered within tolerance but completed late. Check wake time and queuing.",
        )
      );
    if (miss) {
      const nearby = b.hits.find(
        (x) => x.at < miss.at && x.at + U.c.b.hold >= miss.at,
      );
      return (
        context +
        stamp(miss.at) +
        " · " +
        (nearby
          ? tr(
              "B가 놓친 사건이 직전 검사의 대기 구간에 있습니다. 대기를 줄인 뒤 중복 경보를 확인하세요.|This missed event starts in B’s holdoff. Check extra alarms with a shorter holdoff.",
            )
          : tr(
              "B가 정답과 대응하지 못했습니다. 문턱을 낮출 때 무입력 기록의 오경보도 비교하세요.|No match from B. Check false alarms on quiet records before lowering its threshold.",
            ))
      );
    }
    if (h) {
      const common = j && Math.abs(j.at - h.at) <= U.c.tolerance;
      return (
        context +
        stamp(h.at) +
        " · " +
        (common
          ? tr(
              "A는 추가 검출했고 B는 보류했습니다. 보류도 완전 일치에서 제외합니다.|A added an alarm. B held its decision. Held records do not count as exact.",
            )
          : tr(
              "B가 판단을 보류했습니다. 판정 근거에서 검사 시작과 완료 시각을 대조하세요.|B held a decision. Inspect trigger and completion times.",
            )) +
        " " +
        tr("B 완료|B done") +
        " " +
        stamp(h.decision) +
        "."
      );
    }
    if (ev || j)
      return (
        context +
        (ev ? "B " : "A ") +
        stamp((ev || j).at) +
        " · " +
        tr(
          "정답과 대응하지 않은 검출입니다. 반사와 시각이 가깝더라도 원인을 확정할 수 없습니다.|Unmatched detection. Timing alone cannot prove an echo caused it.",
        )
      );
    if (t.clipped || row.tb.clipped)
      return (
        context +
        tr(
          "측정 범위를 넓혀 다시 확인하세요.|Retest with a wider measurement range.",
        )
      );
    if (a.result.status !== "ok")
      return (
        context +
        tr(
          "이 기록에서는 B만 일치합니다. 전체 기록과 비용을 함께 확인하세요.|Only B matched here. Review costs across all records.",
        )
      );
    return (
      context +
      (span.length
        ? tr(
            "두 방식 모두 기한 안에 정답과 일치합니다. 다른 간격이나 잡음 조건에서도 다시 확인하세요.|Both readers matched on time. Repeat with other timing or noise conditions.",
          )
        : tr(
            "추가 검출이 없는 기록입니다. 무입력 조건에서도 기상 비용이 생겼는지 확인하세요.|No extra alarms. Check wake costs even without events.",
          ))
    );
  }
  function verdict(s) {
    if (!s.a.count) return tr("정밀 채점 보류|Scoring unavailable");
    if (s.issues.length) return tr("기준 A 유지 검토|Retain A for review");
    return tr("B 재시험 권장|Retest B independently");
  }
  function comparison() {
    const { focus: r, c, s } = U;
    const output = both((k) => {
      const m = r[k],
        g = m.result,
        h = m.hits.filter((x) => x.state === "hit");
      return `<div><b class="sw${k.toUpperCase()}">${k.toUpperCase()} · ${L(c[k].method)}</b><span>${L(g.status)}</span><small>${tr("검출|Hits")} ${h.length}　${tr("보류|Held")} ${g.held}</small><small style="display:block">${fmt(c[k].threshold, 6)} ${r.ta.unit}</small></div>`;
    });
    const compare = [
      met(s, "오경보|Extras", (v) => (v.count ? fmt(v.fp) : "—")),
      met(s, "누락 (초과 포함)|Miss incl. late", (v) =>
        v.count ? fmt(v.miss) : "—",
      ),
      met(s, "보류|Holds", (v) => fmt(v.held)),
      met(s, "지연 p95 · µs|P95 lag · µs", (v) => fmt(v.p95)),
      met(s, "CPU 기상|CPU wakes", (v) => fmt(v.stats.wakes)),
      met(s, "추정 µJ/기록|Est. µJ/record", (v) => fmt(v.mean, 3)),
    ];
    const cur = [
      met(r, "첫 검출|First hit", (v) => {
        let t = v.hits.find((h) => h.state === "hit");
        return t ? stamp(t.at) : "—";
      }),
      met(r, "처리 완료|Decision", (v) => {
        let t = v.hits.find((h) => h.state === "hit");
        return t ? stamp(t.decision) : "—";
      }),
    ];
    $("comparison").innerHTML =
      `<div><div class="duo">${output}</div>${table(null, cur, true)}<p class="muted">${tr(c.changeSensor ? "센서별 파형 · 같은 자극|Same excitation · two sensors" : "동일 관측 · 판독기 비교|Same observation · two readers")}</p></div><div><hr class="sectionLine"><div class="line"><b>${tr("전체 완전 일치율|Exact records")}</b><small>${s.a.count} / ${s.a.all} ${tr("채점|scored")}</small></div><div class="metrics">${both(
        (k) => {
          const v = s[k];
          return `<div><b class="sw${k.toUpperCase()}">${pct(v.rate)}</b><div class="progress"><span class="${k === "b" ? "cool" : ""}" style="width:${(v.rate ?? 0) * 100}%"></span></div><small>${k.toUpperCase()}　${v.count ? v.exact + " / " + v.count : tr("채점 불가|Unscored")}</small></div>`;
        },
      )}</div>${table(null, compare, true)}<p class="muted">${tr("지연은 기한 내 대응 기준 · 비용은 추정|On-time matches only · cost model")}</p></div>`;
    $("explain").innerHTML =
      `<strong>${tr("해석|Readout")}</strong>${esc(why(r))}`;
  }
  function details() {
    const r = U.focus,
      { ta: t } = r,
      rows = [];
    const ps = (x) => (x == null ? "—" : fmt(x, 4));
    for (let k of ["a", "b"]) {
      const m = r[k],
        g = m.result,
        map = new Map(g.matches?.map((y) => [y.hit, y]));
      for (let h of m.hits) {
        let y = map.get(h),
          state = y
            ? y.valid
              ? "matched"
              : "late"
            : h.state === "hit"
              ? g.graded
                ? "extra"
                : g.status
              : h.state;
        rows.push({
          at: h.at,
          cols: [
            k.toUpperCase(),
            ps(h.at),
            ps(h.ready),
            ps(h.decision),
            L(state),
            ps(y?.event.at),
            ps(y?.delay),
            ps(h.value),
            h.second ? "2" : "1",
            h.wake ? "1" : "0",
          ],
        });
      }
      for (let e of g.misses ?? [])
        rows.push({
          at: e.at,
          cols: [
            k.toUpperCase(),
            "—",
            "—",
            "—",
            L("miss"),
            ps(e.at),
            "—",
            "—",
            "—",
            "—",
          ],
        });
    }
    rows.sort((a, b) => a.at - b.at);
    const text = `<p class="blurb">${esc(why(r))}</p><p class="sub">${tr("모든 시각은 µs입니다. 행을 선택해 해당 구간을 확대하세요. 점수 열은 원 단위입니다.|Times in µs. Click a row to inspect its interval. Score is in source units.")}</p>
 <div class="pair">${both((k) => {
   let m = r[k];
   return `<div class="block"><b class="sw${k.toUpperCase()}">${k.toUpperCase()} · ${L(U.c[k].method)}</b>　${status(m.result.status)}<p>${tr("영점|Zero")} ${ps(m.zero)}　${tr("검사 시작|Trigger")} ${ps(m.trigger)}　${tr("문턱|Level")} ${ps(m.threshold)} ${t.unit}</p><span class="sub">${tr("포화 표본|Clipped samples")} ${(k === "a" ? r.ta : r.tb).clipped} · ${ps(m.energy.total)} µJ</span></div>`;
 })}</div>
 <h3>${tr("정답 사건|Reference events")}</h3><div class="actions">${
   !t.labels
     ? L("unlabelled")
     : t.labels.length
       ? t.labels
           .slice(0, 60)
           .map(
             (x) =>
               `<button data-go="${x.at}" class="border">${kind(x.kind)} ${ps(x.at)}</button>`,
           )
           .join("")
       : tr("사건 없음|No event")
 }${t.labels?.length > 60 ? "…" : ""}</div>
 <h3>${tr("처리 이력|Decision log")} · ${fmt(rows.length)}</h3><div class="scroll">${table(
   [
     "",
     tr("시작|Start"),
     tr("자료 확보|Ready"),
     tr("완료|Done"),
     tr("대조|Match"),
     tr("정답|Ref."),
     tr("지연|Lag"),
     tr("점수|Score"),
     tr("단계|Stage"),
     tr("기상|Wake"),
   ],
   rows
     .slice(0, 400)
     .map(
       (row) =>
         `<tr class="linkRow" data-go="${row.at}">${row.cols.map((v, i) => `<td>${i === 0 ? `<button>${v}</button>` : v}</td>`).join("")}</tr>`,
     ),
 )}</div>${rows.length > 400 ? tr("처음 400개만 표시합니다. 전체는 CSV에서 확인하세요.|First 400 only. Export CSV for all.") : ""}`;
    modal(
      U.rowName(t),
      text,
      btn("done", "닫기|Close") +
        btn("eventCSV", "사건 CSV|Event CSV", "black", "down"),
      true,
    );
    bind("eventCSV", () =>
      U.download("events.csv", T.eventsCsv({ ...U.s, list: [r] })),
    );
    q("[data-go]").forEach(
      (e) =>
        (e.onclick = () => {
          U.close();
          U.locate(+e.dataset.go);
          $("chart").focus({ preventScroll: true });
          $("chart").scrollIntoView({ block: "nearest" });
        }),
    );
  }
  Object.assign(U, { both, met, why, verdict, comparison, details });
})(globalThis.TouchUI, globalThis.ILTouch);
