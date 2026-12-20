/* Toast notifications and confetti. */
(() => {
  "use strict";
  const { $, icon, escapeHtml } = FF;
  const toasts = new Map();

  function dismiss(id) {
    toasts.get(id)?.remove();
    toasts.delete(id);
  }

  /* toast({id, tone, title, text, action: {label, run}, duration}); duration 0 = stays. */
  function toast({ id = Symbol("toast"), tone = "neutral", title, text = "", action, duration = 5000 }) {
    dismiss(id);
    const node = document.createElement("div");
    node.className = "toast";
    node.dataset.tone = tone;
    node.setAttribute("role", tone === "bad" ? "alert" : "status");
    node.innerHTML = `<span class="toast-icon">${icon(tone === "good" ? "check" : tone === "neutral" ? "info" : "alert")}</span>
      <div class="toast-body"><strong>${escapeHtml(title)}</strong>${text ? `<p>${escapeHtml(text)}</p>` : ""}</div>`;
    if (action) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-small";
      button.textContent = action.label;
      button.addEventListener("click", () => action.run(button));
      node.append(button);
    }
    $("toasts").append(node);
    toasts.set(id, node);
    if (duration) setTimeout(() => { if (toasts.get(id) === node) dismiss(id); }, duration);
  }

  function confetti() {
    if (FF.reducedMotion.matches) return;
    const canvas = $("confetti"), ctx = canvas.getContext("2d");
    const w = (canvas.width = innerWidth), h = (canvas.height = innerHeight);
    const colors = ["#2eff8a", "#b6ffd6", "#ffffff", "#ffb829", "#12b85c"];
    const unit = h / 1080;
    const pieces = Array.from({ length: 170 }, (_, i) => {
      const left = i % 2 === 0;
      return {
        x: left ? 0 : w, y: h * 0.75,
        vx: (left ? 1 : -1) * (350 + Math.random() * 950) * unit,
        vy: -(750 + Math.random() * 850) * unit,
        size: (8 + Math.random() * 10) * unit, spin: Math.random() * 6, rate: 3 + Math.random() * 9,
        color: colors[i % colors.length],
      };
    });
    const start = performance.now();
    let last = start;
    (function frame(now) {
      const dt = Math.min(0.05, Math.max(0, now - last) / 1000), age = (now - start) / 1000;
      last = now;
      ctx.clearRect(0, 0, w, h);
      if (age > 4) return;
      ctx.globalAlpha = Math.min(1, 4 - age);
      for (const p of pieces) {
        p.vy += 1150 * unit * dt;
        p.vx *= 1 - 0.9 * dt;
        if (p.vy > 330 * unit) p.vy = 330 * unit;
        p.x += p.vx * dt; p.y += p.vy * dt; p.spin += p.rate * dt;
        ctx.setTransform(Math.cos(p.spin), Math.sin(p.spin), -Math.sin(p.spin) * 0.6, Math.cos(p.spin) * 0.6, p.x, p.y);
        ctx.fillStyle = p.color;
        ctx.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.66);
      }
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      requestAnimationFrame(frame);
    })(start);
  }

  FF.toast = toast;
  FF.dismissToast = dismiss;
  FF.confetti = confetti;
})();
