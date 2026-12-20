/* Rings, the joint-angle gauge, the live angle chart and the summary bars. */
(() => {
  "use strict";
  const { escapeHtml } = FF;

  const ANGLE_MIN = 20, ANGLE_MAX = 180;

  /* Progress ring. The circle uses pathLength=100, so the offset is a percentage. */
  function ringMarkup(width = 8) {
    const r = 50 - width / 2;
    return `<svg class="ring" viewBox="0 0 100 100" aria-hidden="true">
      <circle class="ring-track" cx="50" cy="50" r="${r}" stroke-width="${width}"/>
      <circle class="ring-value" cx="50" cy="50" r="${r}" stroke-width="${width}"
              pathLength="100" stroke-dasharray="100 100" stroke-dashoffset="100"/></svg>`;
  }

  function setRing(root, percent, tone) {
    const value = root.querySelector(".ring-value");
    const offset = String(100 - Math.max(0, Math.min(100, percent || 0)));
    if (value.style.strokeDashoffset !== offset) {
      value.style.strokeDashoffset = offset;
      value.style.opacity = percent > 0 ? 1 : 0;  // a round cap would show as a dot at 0
    }
    if (tone) root.dataset.tone = tone;
  }

  // ------------------------------------------------------------------ gauge
  const CX = 120, CY = 116, R = 92;
  const clampAngle = (a) => Math.max(ANGLE_MIN, Math.min(ANGLE_MAX, a));
  const toTurn = (a) => ((clampAngle(a) - ANGLE_MIN) / (ANGLE_MAX - ANGLE_MIN)) * 180;

  function gaugePoint(angle, radius) {
    const r = ((180 + toTurn(angle)) * Math.PI) / 180;
    return `${(CX + Math.cos(r) * radius).toFixed(2)} ${(CY + Math.sin(r) * radius).toFixed(2)}`;
  }
  const gaugeArc = (from, to, radius = R) =>
    `M${gaugePoint(from, radius)}A${radius} ${radius} 0 0 1 ${gaugePoint(to, radius)}`;

  function createGauge(svg) {
    svg.setAttribute("viewBox", "0 0 240 130");
    svg.innerHTML = `
      <path class="gauge-track" d="${gaugeArc(ANGLE_MIN, ANGLE_MAX)}"/>
      <path class="gauge-zone"/><path class="gauge-lockout"/><g class="gauge-ticks"></g>
      <g class="gauge-needle"><path d="M${CX - R + 9} ${CY}L${CX - 59} ${CY - 5}V${CY + 5}Z"/></g>`;
    const needle = svg.querySelector(".gauge-needle");
    return {
      setTarget({ target, lockout }) {
        svg.querySelector(".gauge-zone").setAttribute("d", gaugeArc(ANGLE_MIN, target));
        svg.querySelector(".gauge-lockout").setAttribute("d", lockout ? gaugeArc(lockout, ANGLE_MAX) : "");
        svg.querySelector(".gauge-ticks").innerHTML = [target, lockout].filter(Boolean).map((a) => {
          const [x, y] = gaugePoint(a, R + 15).split(" ");
          return `<text x="${x}" y="${y}">${a}°</text>`;
        }).join("");
      },
      setAngle(angle) {
        needle.style.transform = `rotate(${toTurn(angle).toFixed(2)}deg)`;
      },
      setActive(active) { svg.classList.toggle("idle", !active); },
    };
  }

  // ------------------------------------------------------------- live chart
  function createSparkline(canvas, seconds = 10) {
    const ctx = canvas.getContext("2d");
    let width = 0, height = 0, scale = 1, samples = [], target = null;
    // `now` is the caller's clock: stop advancing it and the trace stays in place

    new ResizeObserver(([entry]) => {
      scale = Math.min(window.devicePixelRatio || 1, 2);
      width = entry.contentRect.width;
      height = entry.contentRect.height;
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
    }).observe(canvas);

    return {
      setTarget(value) { target = value; },
      clear() { samples = []; },
      push(time, angle) {
        samples.push([time, angle]);
        while (samples.length && time - samples[0][0] > seconds * 1000 + 300) samples.shift();
      },
      draw(now) {
        if (!width) return;
        const size = Math.max(10, height * 0.085), gutter = size * 2.8, bottom = height - size * 1.5;
        const x = (t) => width - 5 - ((now - t) / (seconds * 1000)) * (width - gutter - 5);
        const y = (a) => 6 + (1 - (clampAngle(a) - ANGLE_MIN) / (ANGLE_MAX - ANGLE_MIN)) * (bottom - 6);

        ctx.setTransform(scale, 0, 0, scale, 0, 0);
        ctx.clearRect(0, 0, width, height);
        ctx.font = `600 ${size}px "Segoe UI", system-ui, sans-serif`;
        ctx.textBaseline = "middle";
        ctx.textAlign = "left";
        ctx.lineWidth = 1;

        if (target) {
          ctx.fillStyle = "rgba(46,255,138,.11)";
          ctx.fillRect(gutter, y(target), width - gutter, bottom - y(target));
          ctx.strokeStyle = "rgba(46,255,138,.55)";
          ctx.setLineDash([5, 5]);
          ctx.beginPath(); ctx.moveTo(gutter, y(target)); ctx.lineTo(width, y(target)); ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = "#2eff8a";
          ctx.fillText(`${target}°`, 0, y(target));
        }
        ctx.fillStyle = "#93a19a";
        ctx.fillText("180°", 0, y(180) + size / 2);
        ctx.fillText("10 s ago", gutter, height - size / 2);
        ctx.textAlign = "right";
        ctx.fillText("now", width, height - size / 2);
        ctx.strokeStyle = "rgba(255,255,255,.1)";
        ctx.beginPath(); ctx.moveTo(gutter, bottom); ctx.lineTo(width, bottom); ctx.stroke();

        ctx.save();
        ctx.beginPath(); ctx.rect(gutter, 0, width - gutter, height); ctx.clip();
        ctx.strokeStyle = "#f2f7f4";
        ctx.lineWidth = Math.max(2, height * 0.016);
        ctx.lineJoin = ctx.lineCap = "round";
        ctx.beginPath();
        let drawing = false;
        for (const [t, a] of samples) {
          if (a === null) { drawing = false; continue; }  // readings stopped here: break the line
          if (drawing) ctx.lineTo(x(t), y(a)); else ctx.moveTo(x(t), y(a));
          drawing = true;
        }
        ctx.stroke();
        const last = samples[samples.length - 1];
        if (last && last[1] !== null) {
          ctx.fillStyle = target && last[1] <= target ? "#2eff8a" : "#f2f7f4";
          ctx.beginPath(); ctx.arc(x(last[0]), y(last[1]), ctx.lineWidth * 1.7, 0, 7); ctx.fill();
        }
        ctx.restore();
      },
    };
  }

  /* Stacked horizontal bars: good / needs work / not judged. */
  function barsMarkup(rows) {
    const max = Math.max(1, ...rows.map((r) => r.reps));
    return rows.map((r) => {
      const part = (n, cls, name) => n
        ? `<span class="bar-part ${cls}" style="flex:${n}" title="${n} ${name}"></span>` : "";
      const unjudged = r.reps - r.assessed;
      return `<div class="bar-row">
        <span class="bar-label">${escapeHtml(r.label)}</span>
        <span class="bar-track"><span class="bar" style="width:${(100 * r.reps) / max}%">
          ${part(r.good, "good", "good form")}${part(r.assessed - r.good, "warn", "needs work")}${part(unjudged, "neutral", "not judged")}
        </span></span><span class="bar-value">${r.reps}</span></div>`;
    }).join("");
  }

  FF.charts = { ringMarkup, setRing, createGauge, createSparkline, barsMarkup };
})();
