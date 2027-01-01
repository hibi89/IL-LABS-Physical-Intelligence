function surface(id) {
  const c = document.getElementById(id),
    w = c.clientWidth,
    h = c.clientHeight,
    d = window.devicePixelRatio || 1;
  c.width = w * d;
  c.height = h * d;
  const ctx = c.getContext("2d");
  ctx.scale(d, d);
  ctx.font = "12px Segoe UI, sans-serif";
  return [ctx, w, h];
}
function plot() {
  const [c, w, h] = surface("chart"),
    X = (f) => 35 + ((w - 60) * f) / p.max,
    Y = (n) => 9 + (h - 34) * (1 - n / 10000);
  c.fillStyle = "#536878";
  c.strokeStyle = "#dce4ea";
  for (const a of [0, 2500, 5000, 7500, 10000]) {
    c.fillText(a / 100 + "%", 0, Y(a) + 4);
    c.beginPath();
    c.moveTo(35, Y(a));
    c.lineTo(w - 25, Y(a));
    c.stroke();
  }
  c.textAlign = "center";
  for (let i = 0; i <= 5; i++)
    c.fillText(fmt((p.max * i) / 5), X((p.max * i) / 5), h - 4);
  if (r.best) {
    c.fillStyle = "#00897618";
    c.fillRect(X(r.first), 9, X(r.last) - X(r.first), h - 34);
  }
  c.lineWidth = 2.6;
  for (const [key, color] of [
    ["slip", "#dc821e"],
    ["press", "#ce4370"],
  ]) {
    c.strokeStyle = color;
    c.beginPath();
    for (const a of r.rows) c.lineTo(X(a.F), Y(a.probability[key] * 10000));
    c.stroke();
  }
  for (const [row, color] of [
    [r.current, "#233750"],
    [r.best, "#008976"],
  ]) {
    if (!row) continue;
    c.setLineDash(row === r.current ? [4, 4] : []);
    c.strokeStyle = color;
    c.lineWidth = 2;
    c.beginPath();
    c.moveTo(X(row.F), 9);
    c.lineTo(X(row.F), Y(0));
    c.stroke();
  }
}
let yaw = 0.48,
  tilt = 0.31;
function draw() {
  const [c, w, h] = surface("scene"),
    t = (r.duration * $("progress").value) / 1000,
    ta = p.speed / p.acc;
  const slip = r.displacement(t),
    detached = slip >= p.travel;
  const distance = p.speed * (ta + p.cruise),
    z =
      t < ta
        ? 0.5 * p.acc * t * t
        : t < ta + p.cruise
          ? p.speed * (t - ta / 2)
          : distance - 0.5 * p.acc * Math.max(0, 2 * ta + p.cruise - t) ** 2;
  let dy = (slip / p.travel) * 55;
  if (detached) {
    let lo = 0,
      hi = t;
    for (let j = 0; j < 18; j++) {
      const mid = (lo + hi) / 2;
      if (r.displacement(mid) >= p.travel) hi = mid;
      else lo = mid;
    }
    dy = 55 + 2600 * (t - hi) ** 2;
  }
  const y = -18 + (42 * z) / distance;
  $("clock").textContent = t.toFixed(2) + " s";
  $("state").textContent = detached
    ? T("공칭 이탈|Detached")
    : slip > 0.00001
      ? T("상대 이동 |Slip ") + slip.toFixed(2) + " mm"
      : T("공칭 유지|Nominal hold");
  const s = Math.min(w / 340, h / 335),
    a = Math.cos(yaw),
    b = Math.sin(yaw),
    v = Math.sin(tilt),
    u = Math.cos(tilt);
  function pt(x, y, z) {
    return [
      w / 2 + s * (x * a - z * b),
      h * 0.61 - s * (y * u - (x * b + z * a) * v),
    ];
  }
  function face(points, color, line) {
    c.beginPath();
    for (const item of points) c.lineTo(...pt(...item));
    if (color) {
      c.closePath();
      c.fillStyle = color;
      c.fill();
    }
    if (line) {
      c.strokeStyle = line;
      c.stroke();
    }
  }
  const steel = ["#dce7ef", "#718da5", "#abc1d2"],
    dark = ["#536d82", "#20364a", "#395269"],
    teal = ["#74f3d8", "#0c8c82", "#23c5af"],
    orange = ["#ffda86", "#b75c23", "#ed963f"];
  function box(x, Y, z, W, H, D, pal) {
    let l = x - W / 2,
      f = x + W / 2,
      g = Y + H / 2,
      k = Y - H / 2,
      m = z + D / 2,
      n = z - D / 2;
    face(
      [
        [l, g, n],
        [f, g, n],
        [f, g, m],
        [l, g, m],
      ],
      pal[0],
    );
    face(
      [
        [f, g, m],
        [f, g, n],
        [f, k, n],
        [f, k, m],
      ],
      pal[1],
    );
    face(
      [
        [l, g, m],
        [f, g, m],
        [f, k, m],
        [l, k, m],
      ],
      pal[2],
    );
  }
  for (let i = -400; i <= 400; i += 32) {
    face(
      [
        [-530, -95, i],
        [530, -95, i],
      ],
      null,
      "#284457",
    );
    face(
      [
        [i, -95, -530],
        [i, -95, 530],
      ],
      null,
      "#284457",
    );
  }
  const shadow = pt(0, -94, 0);
  c.beginPath();
  c.ellipse(...shadow, 95 * s, 18 * s, 0, 0, 7);
  c.fillStyle = "#081b2a88";
  c.fill();
  function jaw(side) {
    box(side * 76, y + 23, 0, 20, 108, 45, steel);
    box(side * 60, y, 0, 12, 56, 44, teal);
    box(side * 76, y + 67, 0, 32, 29, 57, dark);
    for (const d of [12, 35]) {
      let xy = pt(side * 76, y + d, 23);
      c.beginPath();
      c.arc(...xy, 4 * s, 0, 7);
      c.fillStyle = "#314759";
      c.fill();
    }
  }
  jaw(-1);
  if (dy < 280) {
    box(0, y - dy, 0, 108, 75, 76, orange);
    box(0, y + 38 - dy, 0, 20, 1, 76, ["#fce7b3", "#f6cd85", "#ffe8bd"]);
    face(
      [
        [-10, y + 37 - dy, 38],
        [10, y + 37 - dy, 38],
        [10, y - 9 - dy, 38],
        [-10, y - 9 - dy, 38],
      ],
      "#f7c57e",
    );
    for (let i = 0; i < 9; i++)
      box(-46 + i * 3, y - 25 - dy, 39, 1 + (i % 2), 11, 1, dark);
  }
  jaw(1);
  box(0, y + 137, 0, 62, 77, 54, dark);
  box(0, y + 113, 0, 92, 16, 67, steel);
  box(0, y + 91, 0, 204, 37, 74, steel);
  box(0, y + 91, 38, 190, 21, 4, dark);
  box(0, y + 91, 42, 47, 6, 2, teal);
  for (const i of [-1, 1]) {
    const q = pt(i * 108, y, 25);
    c.strokeStyle = "#59ebd0";
    c.lineWidth = 2;
    c.beginPath();
    c.moveTo(q[0] + i * 36 * s, q[1]);
    c.lineTo(...q);
    c.lineTo(q[0] + i * 6, q[1] - 5);
    c.moveTo(...q);
    c.lineTo(q[0] + i * 6, q[1] + 5);
    c.stroke();
  }
  c.fillStyle = "#b7d2e0";
  c.fillText("Y ↑   " + Math.round(z * 1000) + " mm", 16, h - 16);
  c.textAlign = "right";
  c.fillText(
    "F / 2   " +
      fmt(
        (p.force *
          p.gain *
          (1 - (1 - p.initial / 100) * Math.max(0, 1 - (t * 1000) / p.ramp))) /
          2,
      ) +
      " N",
    w - 16,
    h - 16,
  );
}
const scene = document.getElementById("scene");
scene.onpointerdown = (e) => scene.setPointerCapture(e.pointerId);
scene.onpointermove = (e) => {
  if (!scene.hasPointerCapture(e.pointerId)) return;
  yaw = Math.max(0.03, Math.min(1.27, yaw + e.movementX * 0.009));
  tilt = Math.max(0.05, Math.min(0.65, tilt - e.movementY * 0.009));
  draw();
};
document.getElementById("home").onclick = () => {
  yaw = 0.48;
  tilt = 0.31;
  draw();
};
