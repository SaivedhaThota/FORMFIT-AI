/* Exercise illustrations: small articulated figures posed with inverse kinematics. */
(() => {
  "use strict";
  const { EXERCISES } = FF;

  const lerp = (a, b, t) => a + (b - a) * t;
  const mix = (p, q, t) => [lerp(p[0], q[0], t), lerp(p[1], q[1], t)];

  /* Joint between a and b for limb lengths l1, l2; side picks which way it bends. */
  function bend(a, b, l1, l2, side) {
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const d = Math.min(Math.hypot(dx, dy), l1 + l2 - 0.01);
    const along = (l1 * l1 - l2 * l2 + d * d) / (2 * d);
    const off = Math.sqrt(Math.max(0, l1 * l1 - along * along)) * side;
    const ux = dx / d, uy = dy / d;
    return [a[0] + ux * along - uy * off, a[1] + uy * along + ux * off];
  }

  const direction = (from, degrees, length) => {
    const r = (degrees * Math.PI) / 180;
    return [from[0] + Math.sin(r) * length, from[1] - Math.cos(r) * length];
  };

  /* t: 0 = start of the rep, 1 = deepest point. */
  const POSES = {
    squat(t) {
      const ankle = [126, 176], hip = mix([122, 88], [94, 134], t);
      const knee = bend(hip, ankle, 45, 45, -1);
      const shoulder = direction(hip, lerp(3, 30, t), 54);
      const elbow = direction(shoulder, lerp(172, 98, t), 28);
      const wrist = direction(elbow, lerp(160, 84, t), 26);
      return { ankle, hip, knee, shoulder, elbow, wrist,
        head: direction(shoulder, lerp(4, 18, t), 23), toe: [142, 179], angle: "knee",
        work: [[hip, knee]] };
    },
    lunge(t) {
      const ankle = [154, 176], ankle2 = [74, 168];
      const hip = mix([116, 94], [114, 130], t);
      const knee = bend(hip, ankle, 45, 45, -1), knee2 = bend(hip, ankle2, 45, 45, -1);
      const shoulder = direction(hip, 4, 54);
      const elbow = direction(shoulder, lerp(184, 205, t), 28);
      const wrist = direction(elbow, lerp(165, 70, t), 26);
      return { ankle, hip, knee, shoulder, elbow, wrist, ankle2, knee2,
        head: direction(shoulder, 5, 23), toe: [170, 179], toe2: [82, 178], angle: "knee",
        work: [[hip, knee]] };
    },
    pushup(t) {
      const ankle = [34, 170], shoulder = mix([170, 122], [176, 156], t), wrist = [180, 177];
      const at = (f) => mix(ankle, shoulder, f);
      const knee = at(0.31), hip = at(0.62);
      const elbow = bend(shoulder, wrist, 29, 27, 1);
      const len = Math.hypot(shoulder[0] - ankle[0], shoulder[1] - ankle[1]);
      const ux = (shoulder[0] - ankle[0]) / len, uy = (shoulder[1] - ankle[1]) / len;
      return { ankle, hip, knee, shoulder, elbow, wrist,
        head: [shoulder[0] + ux * 23, shoulder[1] + uy * 23 - 3], toe: [38, 180], angle: "elbow",
        work: [[shoulder, elbow]] };
    },
    bicep_curl(t) {
      const ankle = [116, 176], hip = [116, 88], knee = [117, 132];
      const shoulder = [117, 34], elbow = direction(shoulder, 182, 29);
      const wrist = direction(elbow, lerp(168, 32, t), 27);
      return { ankle, hip, knee, shoulder, elbow, wrist,
        head: [119, 11], toe: [132, 179], angle: "elbow", weight: true,
        work: [[shoulder, elbow]] };
    },
  };

  const P = (p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`;
  const path = (...points) => `M${points.map(P).join("L")}`;

  function arc(joint, a, b, radius) {
    const start = Math.atan2(a[1] - joint[1], a[0] - joint[0]);
    let sweep = Math.atan2(b[1] - joint[1], b[0] - joint[0]) - start;
    sweep = Math.atan2(Math.sin(sweep), Math.cos(sweep));
    const at = (r) => [joint[0] + Math.cos(r) * radius, joint[1] + Math.sin(r) * radius];
    return `M${P(at(start))}A${radius} ${radius} 0 0 ${sweep > 0 ? 1 : 0} ${P(at(start + sweep))}`;
  }

  function bodyMarkup(pose) {
    const line = (d, w, cls = "") => `<path class="limb ${cls}" d="${d}" stroke-width="${w}"/>`;
    return [
      pose.ankle2 ? line(path(pose.hip, pose.knee2, pose.ankle2, pose.toe2), 11, "far") : "",
      line(path(pose.hip, pose.knee), 16),
      line(path(pose.knee, pose.ankle), 11),
      line(path(pose.ankle, pose.toe), 9),
      line(path(pose.shoulder, pose.hip), 23, "torso"),
      ...pose.work.map(([a, b]) => line(path(a, b), pose.angle === "knee" ? 16 : 11, "work")),
      pose.angle === "knee" ? line(path(pose.shoulder, pose.elbow), 10, "near") : "",
      line(path(pose.elbow, pose.wrist), 9, "near"),
      pose.weight ? `<circle class="weight" cx="${pose.wrist[0].toFixed(1)}" cy="${pose.wrist[1].toFixed(1)}" r="10"/>` : "",
      `<circle class="head" cx="${pose.head[0].toFixed(1)}" cy="${pose.head[1].toFixed(1)}" r="11.5"/>`,
    ].join("");
  }

  function jointMarkup(pose) {
    const knee = pose.angle === "knee";
    const joint = knee ? pose.knee : pose.elbow;
    const a = knee ? pose.hip : pose.shoulder, b = knee ? pose.ankle : pose.wrist;
    return `<path class="angle-arc" d="${arc(joint, a, b, 22)}"/>
      <circle class="joint-halo" cx="${joint[0].toFixed(1)}" cy="${joint[1].toFixed(1)}" r="9"/>
      <circle class="joint" cx="${joint[0].toFixed(1)}" cy="${joint[1].toFixed(1)}" r="4"/>`;
  }

  const REST = { bicep_curl: 0.6 };  // pose shown when the figure is not moving

  /* Build the illustration inside an <svg>. Returns move(t); without t it rests. */
  function mount(svg, exercise) {
    const pose = POSES[exercise];
    svg.setAttribute("viewBox", "0 -6 220 194");
    svg.innerHTML = `<ellipse class="ground" cx="112" cy="182" rx="98" ry="5"/>
      <g class="ghost">${bodyMarkup(pose(0))}</g><g class="figure"></g>`;
    const figure = svg.querySelector(".figure");
    const move = (t = REST[exercise] ?? 1) => { const p = pose(t); figure.innerHTML = bodyMarkup(p) + jointMarkup(p); };
    move();
    return move;
  }

  // ------------------------------------------------- positioning silhouettes
  function smooth(points) {
    let d = `M${P(points[0])}`;
    for (let i = 0; i < points.length; i++) {
      const at = (k) => points[(i + k + points.length) % points.length];
      const [p0, p1, p2, p3] = [at(-1), at(0), at(1), at(2)];
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
      const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += `C${P(c1)} ${P(c2)} ${P(p2)}`;
    }
    return `${d}Z`;
  }

  const FRONT_HALF = [
    [100, 10], [120, 18], [127, 42], [119, 64], [112, 74], [116, 86], [142, 95], [157, 112],
    [163, 150], [170, 196], [174, 234], [168, 250], [158, 240], [152, 202], [143, 158],
    [139, 146], [136, 188], [142, 228], [143, 282], [136, 332], [133, 388], [142, 408],
    [134, 417], [114, 416], [111, 396], [110, 338], [107, 284],
  ];
  const FRONT = [...FRONT_HALF, [100, 250],
    ...FRONT_HALF.slice(1).reverse().map(([x, y]) => [200 - x, y])];
  const SIDE = [
    [104, 10], [124, 18], [130, 40], [126, 60], [114, 72], [114, 84], [126, 102], [130, 140],
    [126, 190], [130, 230], [128, 282], [120, 332], [114, 390], [140, 406], [140, 417],
    [92, 417], [90, 396], [88, 336], [88, 284], [78, 236], [84, 196], [76, 146], [78, 104],
    [90, 84], [88, 70], [80, 46], [86, 18],
  ];
  const PLANK = [
    [14, 168], [26, 150], [70, 140], [140, 118], [212, 92], [292, 72], [336, 60], [356, 46],
    [380, 36], [402, 48], [404, 72], [388, 88], [368, 94], [362, 116], [362, 152], [378, 168],
    [372, 178], [340, 178], [338, 150], [334, 118], [300, 118], [222, 138], [140, 156],
    [60, 172], [38, 186], [20, 184],
  ];

  function silhouette(exercise) {
    const plank = exercise === "pushup";
    const points = plank ? PLANK : EXERCISES[exercise].view === "Front" ? FRONT : SIDE;
    return `<svg viewBox="${plank ? "0 20 418 180" : "0 0 200 428"}" aria-hidden="true">
      <path class="silhouette" d="${smooth(points)}"/></svg>`;
  }

  FF.art = { mount, silhouette };
})();
