"use strict";
((U, T) => {
  const {
    $,
    q,
    tr,
    esc,
    fmt,
    tag,
    options,
    btn,
    L,
    bind,
    modal,
    error,
    toast,
  } = U;
  const workerSource = Array.from(
    document.querySelectorAll("script[data-core]"),
    (s) => s.textContent,
  ).join("\n");
  let active = null;
  function work(op, args) {
    if (active) T.fail("busy");
    const t0 = performance.now();
    if (!workerSource) return Promise.resolve(T[op](...args));
    const task = `onmessage=async e=>{try{postMessage({value:await ILTouch[e.data.op](...e.data.args)})}catch(err){postMessage({error:{code:err.code,detail:err.detail,message:err.message}})}}`;
    const url = URL.createObjectURL(
      new Blob([workerSource, "\n", task], { type: "text/javascript" }),
    );
    return new Promise((resolve, reject) => {
      let worker;
      try {
        worker = new Worker(url);
      } catch {
        URL.revokeObjectURL(url);
        resolve(T[op](...args));
        return;
      }
      let timer = setTimeout(() => {
        if ($("dialog").open) U.close();
        modal(
          tr("기록을 계산하고 있어요|Analyzing records"),
          `<progress style="width:100%;margin-top:16px"></progress><p class="muted">${tr("중단하면 기존 결과를 유지합니다.|Cancelling keeps the previous study.")}</p>`,
          btn("stop", "계산 중단|Cancel"),
        );
        $("stop").onclick = cancel;
      }, 350);
      function finish(value, err) {
        if (active !== cancel) return;
        worker.terminate();
        URL.revokeObjectURL(url);
        clearTimeout(timer);
        active = null;
        if ($("stop")) U.close();
        if (err) reject(err);
        else {
          U.time = performance.now() - t0;
          resolve(value);
        }
      }
      const cancel = () => finish(null, { code: "cancel" });
      active = cancel;
      worker.onmessage = (e) => finish(e.data.value, e.data.error);
      worker.onerror = (e) => {
        e.preventDefault();
        finish(null, { message: e.message });
      };
      worker.postMessage({ op, args });
    });
  }
  function clean() {
    if (active) {
      toast(tr("계산이 끝나면 다시 시도하세요.|Wait for the analysis."));
      return false;
    }
    if (U.dirty) {
      warning();
      toast(
        tr(
          "조건이 변경됐습니다. 다시 분석하거나 되돌리세요.|Analyze or revert changed inputs first.",
        ),
      );
      return false;
    }
    return true;
  }
  function warning() {
    $("banner").hidden = !U.dirty;
    $("banner").innerHTML = U.dirty
      ? `<span>${tr("입력이 바뀌었습니다. 현재 표와 파형은 이전 결과입니다.|Inputs changed. The chart and tables still show the previous result.")}</span>${btn("undo", "되돌리기|Revert")}`
      : "";
    if ($("undo"))
      $("undo").onclick = () => {
        U.dirty = false;
        U.controls();
        warning();
      };
    $("checkline").textContent = U.dirty
      ? tr("다시 분석하면 변경을 적용합니다.|Analyze to apply changes.")
      : "";
    for (const k of ["save", "csv", "pdf"]) $(k).disabled = U.dirty;
  }
  function mark() {
    U.dirty = true;
    warning();
  }
  function unsaved() {
    return (
      !(U.changed || U.dirty) ||
      confirm(
        tr(
          "저장하지 않은 변경을 버리고 다른 검토를 열까요?|Discard unsaved changes and open another study?",
        ),
      )
    );
  }
  async function reset(mode) {
    if (active || !unsaved()) return;
    try {
      await compute(T.sample(mode), { fresh: true });
    } catch (e) {
      error(e);
    }
  }
  function syncRecord() {
    const row = U.focus,
      t = row.ta;
    $("record").value = row.index;
    $("prev").disabled = row.index === 0;
    $("next").disabled = row.index === U.s.list.length - 1;
    $("truth").disabled = !t.labels;
    $("truth").setAttribute(
      "aria-pressed",
      String(Boolean(t.labels) && U.showTruth),
    );
    $("timeSpec").textContent = fmt(t.values.length) + " × " + U.stamp(t.dt, 6);
    $("zoomTarget").textContent = tr(
      U.c.mode === "impact" ? "다음 신호|Next pulse" : "변화 확대|Onset",
    );
    $("legend").innerHTML =
      `<b class="swA"><i class="dot"></i>A ${L(U.c.a.method)}</b><b class="swB"><i class="dot"></i>B ${L(U.c.b.method)}</b><span>${tr("● 검출　□ 보류　× 기각　┤ 완료|● Hit　□ Held　× Rejected　┤ Done")}</span>`;
    U.comparison();
  }
  function select(i, view = null, mode = "render") {
    if (!U.s.list[i]) return;
    U.pause();
    U.focus = T.focus(U.c, U.s.list[i]);
    U.view = view ? { ...view, lang: U.lang } : U.defaultView(U.focus);
    syncRecord();
    U.paint();
    if (mode === "render" && U.tab === "all") U.bench();
  }
  function render(view = null, keep = false) {
    const { c, s } = U;
    $("toast").hidden = true;
    U.translate();
    warning();
    $("title").value = c.title;
    $("headline").textContent = tr(
      c.mode === "impact"
        ? "접촉 신호 분석|Contact signals"
        : "미끄럼 신호 분석|Slip signals",
    );
    $("origin").innerHTML =
      tag(
        tr(c.data ? "CSV 기록|CSV input" : "합성 예제|Synthetic"),
        c.data ? "ok" : "warn",
      ) +
      (c.data
        ? `<span class="fileName" title="${esc(c.data.name)}">${esc(c.data.name)}</span>`
        : "");
    $("stamp").textContent =
      `v${T.ENGINE}　·　${tr("오프라인 검토용　·　비용은 가정값|Offline review　·　Modeled costs")}` +
      (U.runTime == null
        ? ""
        : "　·　" +
          tr("로컬 분석|Local analysis") +
          " " +
          fmt(U.runTime, 0) +
          " ms");
    U.controls();
    $("record").innerHTML = options(
      s.list.map((x, i) => [
        i,
        String(i + 1).padStart(2, "0") + "  /  " + U.rowName(x.ta),
      ]),
      view?.index || 0,
    );
    select(view?.index || 0, view, "skip");
    U.bench();
  }
  async function compute(c, opts = {}) {
    T.validate(c);
    U.pause();
    const start = performance.now(),
      s = await work("study", [c]);
    const view = opts.view || (opts.keep ? U.view : null);
    if (view) {
      const t = s.list[view.index]?.ta;
      if (
        !t ||
        view.start < t.start - 1e-7 ||
        view.end > T.end(t) + 1e-7 ||
        view.end - view.start < t.dt * 0.99
      )
        T.fail("view");
    }
    if ($("dialog").open) U.close();
    U.s = s;
    U.c = c;
    U.dirty = false;
    U.changed = !opts.fresh;
    U.runTime = performance.now() - start;
    U.retest = null;
    U.batch = null;
    U.lotFiles = [];
    U.priority = "loss";
    U.guard = false;
    U.scanned = null;
    U.grid = null;
    U.lastScan = null;
    if (opts.view) U.lang = opts.view.lang;
    if (!opts.keep) {
      U.page = 0;
      U.tab = "all";
      U.filter = "all";
      U.search = "";
      U.showTruth = opts.view?.truth !== false;
    }
    if (opts.tab) U.tab = opts.tab;
    render(view);
  }
  function init() {
    U.chartKeys();
    $("dialog").oncancel = (e) => {
      if (active) {
        e.preventDefault();
        active();
      }
    };
    $("close").onclick = () => (active ? active() : U.close());
    $("reset").onclick = () => reset(U.c.mode);
    $("settings").oninput = (e) => {
      e.target.removeAttribute("aria-invalid");
      mark();
    };
    $("settings").onsubmit = async (e) => {
      e.preventDefault();
      if (active) return;
      try {
        const c = T.clone(U.c);
        c.changeSensor = !!$("separate")?.checked;
        U.gather($("params"), c);
        await compute(c, { tab: U.tab });
        toast(tr("분석을 마쳤습니다.|Analysis complete."));
      } catch (e) {
        $("checkline").textContent = U.message(e);
        error(e);
      }
    };
    $("title").oninput = (e) => {
      U.c.title = e.target.value;
      U.changed = true;
    };
    bind("lang", () => {
      U.lang = U.lang === "ko" ? "en" : "ko";
      render(U.view);
    });
    bind("editReaders", () => U.settingsDialog(false));
    bind("details", () => U.details());
    $("prev").onclick = () => select(U.focus.index - 1);
    $("next").onclick = () => select(U.focus.index + 1);
    $("record").onchange = (e) => select(+e.target.value);
    for (const e of q("[data-tab]"))
      e.onclick = () => {
        if (clean()) {
          U.tab = e.dataset.tab;
          U.bench();
          e.scrollIntoView({ block: "nearest", inline: "nearest" });
        }
      };
    window.addEventListener("beforeunload", (e) => {
      if (U.changed || U.dirty) {
        e.preventDefault();
        e.returnValue = true;
      }
    });
    document.addEventListener("keydown", (e) => {
      if ($("dialog").open || (!e.ctrlKey && !e.metaKey)) return;
      const id = { s: "save", o: "open", p: "pdf" }[e.key.toLowerCase()];
      if (id) {
        e.preventDefault();
        $(id).click();
      }
    });
    U.fileKeys();
    bind("wOpen", () => U.windowOpen());
    bind("measure", () => U.measurement());
    U.reportKeys();
    compute(U.c, { fresh: true }).catch(error);
  }
  Object.assign(U, {
    work,
    clean,
    warning,
    mark,
    unsaved,
    reset,
    syncRecord,
    select,
    render,
    compute,
  });
  init();
})(globalThis.TouchUI, globalThis.ILTouch);
