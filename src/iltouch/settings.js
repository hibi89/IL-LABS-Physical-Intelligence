"use strict";
// Values use microseconds, nanometres, nanonewtons and microjoules unless noted.
((T) => {
  const VERSION = "ILTOUCH/1",
    ENGINE = "1.1.0";
  const sensor = {
    mass: 0.5,
    stiffness: 100,
    damping: 0.35,
    coupling: 2,
    leak: 50,
  };
  const source = {
    seed: 7,
    runs: 4,
    gap: 150,
    echoDelay: 116,
    echoRatio: 0.6,
    force: 100,
    second: 0.62,
    width: 12,
    temp: 300,
    noise: 0.012,
    dt: 1,
    bw: 180,
    bits: 12,
    clip: 3,
  };
  const slip = {
    mass: 0.25,
    force: 6,
    mu: 0.6,
    friction: 0.18,
    delay: 200,
    tau: 2,
    points: 64,
    noise: 8,
    common: 1,
  };
  const gate = (method, threshold, hold) => ({
    method,
    threshold,
    hold,
    polarity: "positive",
    debounce: 1,
  });
  const cost = {
    wake: 0.5,
    wakeTime: 12,
    clock: 80,
    idle: 8,
    front: 50,
    conditioning: 20,
    adc: 25,
    storage: 9,
    mac: 3,
    cpu: 42,
    cal: 1000,
    period: 600,
    recheck: 300,
    extra: 0,
  };
  const empty = () => ({
    title: "",
    notes: "",
    mode: "impact",
    source: { ...source },
    slip: { ...slip },
    sensorA: { ...sensor },
    sensorB: { ...sensor },
    changeSensor: false,
    a: gate("edge", 0.18, 36),
    b: gate("cascade", 0.35, 36),
    tolerance: 10,
    deadline: 1000,
    base: 0,
    cost: { ...cost },
    data: null,
    grip: null,
  });
  const limits = {
    source: {
      seed: [1, 2147483647, 1],
      runs: [1, 40, 1],
      gap: [20, 500],
      echoDelay: [15, 500],
      echoRatio: [0, 1.5],
      force: [1, 1000],
      second: [0.05, 1.5],
      width: [3, 40],
      temp: [0, 500],
      noise: [0, 0.5],
      dt: [0.25, 2],
      bw: [1, 500],
      bits: [6, 20, 1],
      clip: [0.01, 100],
    },
    sensor: {
      mass: [0.1, 10],
      stiffness: [5, 500],
      damping: [0.03, 0.95],
      coupling: [0, 100],
      leak: [0, 100],
    },
    slip: {
      mass: [0.01, 5],
      force: [0.1, 100],
      mu: [0.01, 2],
      friction: [0, 2],
      delay: [100, 600, 1],
      tau: [0.1, 50],
      points: [1, 4096, 1],
      noise: [0, 100],
      common: [0, 100],
    },
    gate: {
      threshold: [0.000001, 1000000],
      hold: [0, 1000000],
      debounce: [1, 128, 1],
    },
    cost: {
      wake: [0, 10000],
      wakeTime: [0, 100000],
      clock: [0.1, 5000],
      idle: [0, 1000000],
      front: [0, 1000000],
      conditioning: [0, 1000000],
      adc: [0, 1e6],
      storage: [0, 1e6],
      mac: [0, 1e6],
      cpu: [0, 1e6],
      cal: [0, 1e9],
      period: [0.01, 1e9],
      recheck: [0, 1e6, 1],
      extra: [0, 1e6],
    },
    main: { tolerance: [0.01, 1e6], deadline: [1, 1e8], base: [0, 20000, 1] },
  };
  function fail(code, detail = "") {
    const e = new Error(code + " " + detail);
    e.code = code;
    e.detail = String(detail);
    throw e;
  }
  function check(obj, range, name = "") {
    if (!obj || typeof obj !== "object" || Array.isArray(obj))
      fail("format", name);
    for (const [key, [lo, hi, whole]] of Object.entries(range)) {
      const x = obj[key];
      if (
        !Number.isFinite(x) ||
        x < lo ||
        x > hi ||
        (whole && !Number.isInteger(x))
      )
        fail(
          whole ? "integer" : "range",
          name + key + " (" + lo + "–" + hi + ")",
        );
    }
  }
  function validate(c) {
    check(c, limits.main);
    check(c.source, limits.source, "source.");
    check(c.slip, limits.slip, "slip.");
    check(c.cost, limits.cost, "cost.");
    for (let k of ["sensorA", "sensorB"]) check(c[k], limits.sensor, k + ".");
    for (let k of ["a", "b"]) {
      check(c[k], limits.gate, k + ".");
      if (
        !["edge", "smooth", "cascade"].includes(c[k].method) ||
        !["positive", "absolute", "negative"].includes(c[k].polarity)
      )
        fail("method", k);
    }
    if (
      !["impact", "slip"].includes(c.mode) ||
      typeof c.changeSensor !== "boolean"
    )
      fail("format", "mode");
    if (
      typeof c.title !== "string" ||
      c.title.length > 88 ||
      typeof c.notes !== "string" ||
      c.notes.length > 2000
    )
      fail("format", "title / notes");
    if (c.data !== null) {
      if (c.changeSensor) fail("importSensor");
      T.validateData(c.data, c.mode);
    } else if (c.mode === "impact") {
      if (![0.25, 0.5, 1, 2].includes(c.source.dt)) fail("format", "dt");
      if (c.source.bw * c.source.dt > 500) fail("nyquist");
    } else if (c.changeSensor) fail("importSensor");
    if (c.tolerance > c.deadline) fail("timing");
    if (c.grip !== null) T.checkGrip(c.grip);
    return c;
  }
  function sample(mode = "impact") {
    let c = empty();
    if (mode === "slip") {
      c.mode = "slip";
      c.a = gate("edge", 5, 150000);
      c.b = gate("smooth", 5, 150000);
      c.b.debounce = 3;
      c.tolerance = 20000;
      c.deadline = 100000;
    }
    return c;
  }
  const clone = (v) => JSON.parse(JSON.stringify(v));
  Object.assign(T, {
    VERSION,
    ENGINE,
    limits,
    fail,
    check,
    validate,
    sample,
    clone,
    gate,
  });
})((globalThis.ILTouch ??= {}));
