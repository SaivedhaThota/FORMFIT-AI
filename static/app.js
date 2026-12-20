(() => {
  "use strict";

  const POLL_MS = 200;
  const LABELS = { squat: "Squat", pushup: "Push-up", bicep_curl: "Bicep Curl", lunge: "Lunge" };
  const BADGES = {
    good: ["Good", "badge-good"],
    warning: ["Check form", "badge-warning"],
    unavailable: ["Not assessed", "badge-unavailable"],
    not_visible: ["Not visible", "badge-unavailable"],
  };

  const $ = (id) => document.getElementById(id);
  const el = {
    reps: $("rep-count"),
    phase: $("phase"),
    angle: $("angle"),
    angleLabel: $("angle-label"),
    badge: $("form-badge"),
    formCard: document.querySelector(".form-card"),
    messages: $("messages"),
    lastRep: $("last-rep"),
    hudExercise: $("hud-exercise"),
    hudFps: $("hud-fps"),
    connection: $("connection"),
    connectionText: $("connection-text"),
    alert: $("camera-alert"),
    alertText: $("camera-alert-text"),
    video: $("video"),
    placeholder: $("video-placeholder"),
    dialog: $("summary-dialog"),
    summaryBody: $("summary-body"),
  };

  el.placeholderText = el.placeholder.querySelector("p");
  const streamUrl = el.video.dataset.src || "/video_feed";
  let streamStarted = false;

  let lastReps = null;
  let lastMessagesKey = "";
  let lastRepKey = "";
  let pending = false;

  // ---------------------------------------------------------------- helpers
  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
    })[c]);
  }

  async function api(path, options = {}) {
    const response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  function setActiveExercise(key) {
    document.querySelectorAll(".exercise-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.exercise === key);
    });
    el.hudExercise.textContent = LABELS[key] || key;
  }

  function setConnection(online) {
    el.connection.classList.toggle("online", online);
    el.connection.classList.toggle("offline", !online);
    el.connectionText.textContent = online ? "Live" : "Server offline";
  }

  // ----------------------------------------------------------------- render
  function render(state) {
    setActiveExercise(state.exercise);

    // Reps (with a little bump animation when it goes up)
    if (lastReps !== null && state.rep_count > lastReps) {
      el.reps.classList.remove("bump");
      void el.reps.offsetWidth;
      el.reps.classList.add("bump");
    }
    lastReps = state.rep_count;
    el.reps.textContent = state.rep_count;

    el.phase.textContent = state.movement_phase || "—";
    el.angleLabel.textContent = `${state.angle_label || "Joint"} angle`;
    el.angle.textContent =
      state.primary_angle === null || state.primary_angle === undefined
        ? "—"
        : Math.round(state.primary_angle);

    // Form badge + messages
    const status = BADGES[state.form_status] ? state.form_status : "unavailable";
    const [badgeText, badgeClass] =
      BADGES[state.landmarks_visible === false ? "not_visible" : status];
    el.badge.textContent = badgeText;
    el.badge.className = `badge ${badgeClass}`;
    el.formCard.classList.remove("status-good", "status-warning", "status-unavailable");
    el.formCard.classList.add(`status-${status}`);

    const messages = state.feedback_messages || [];
    const messagesKey = messages.join("|");
    if (messagesKey !== lastMessagesKey) {
      el.messages.innerHTML = messages.map((m) => `<li>${escapeHtml(m)}</li>`).join("");
      lastMessagesKey = messagesKey;
    }

    renderLastRep(state.last_rep_summary);

    el.hudFps.textContent = state.fps ? `${state.fps.toFixed(0)} fps` : "— fps";

    // Camera status drives the placeholder (MJPEG <img> load events are unreliable)
    if (state.camera_error) {
      el.alertText.textContent = state.camera_error;
      el.alert.hidden = false;
    } else {
      el.alert.hidden = true;
    }
    updateVideo(state);
  }

  function updateVideo(state) {
    const live = !state.camera_error && state.camera_running !== false && state.fps > 0;

    if (live) {
      // Start (or restart) the stream if it was never started or was stopped
      if (!streamStarted) startStream();
      el.placeholder.hidden = true;
    } else {
      el.placeholderText.textContent = state.camera_error
        ? "Camera unavailable"
        : "Waiting for camera…";
      el.placeholder.hidden = false;
      if (state.camera_error) streamStarted = false;
    }
  }

  function startStream() {
    // Cache-busting query so the browser never reuses a stale/finished stream
    el.video.src = `${streamUrl}?t=${Date.now()}`;
    streamStarted = true;
  }

  function renderLastRep(summary) {
    const key = JSON.stringify(summary);
    if (key === lastRepKey) return;
    lastRepKey = key;

    if (!summary) {
      el.lastRep.className = "last-rep muted";
      el.lastRep.textContent = "No reps yet";
      return;
    }

    el.lastRep.className = "last-rep";
    let verdict;
    if (summary.good === true) verdict = `<span class="good-text">Rep ${summary.rep}: good form</span>`;
    else if (summary.good === false) verdict = `<span class="warn-text">Rep ${summary.rep}: needs work</span>`;
    else verdict = `<span>Rep ${summary.rep} counted</span>`;

    const issues = (summary.messages || []).filter((m) => !m.startsWith("Last rep:"));
    const list = summary.good === false && issues.length
      ? `<ul>${issues.map((m) => `<li>${escapeHtml(m)}</li>`).join("")}</ul>`
      : "";
    el.lastRep.innerHTML = verdict + list;
  }

  function formatDuration(seconds) {
    const s = Math.max(0, Math.round(seconds));
    const m = Math.floor(s / 60);
    return m ? `${m}m ${s % 60}s` : `${s}s`;
  }

  function renderSummary(summary) {
    const plural = (n) => `${n} rep${n === 1 ? "" : "s"}`;

    const exerciseHtml = ([key, stats]) => {
      const feedback = Object.entries(stats.feedback_counts || {}).sort((a, b) => b[1] - a[1]);
      const good = stats.assessed_reps
        ? `${stats.good_form_reps}/${stats.assessed_reps} good form`
        : "form not assessed";
      let details = "";
      if (feedback.length) {
        details = `<ul>${feedback.map(([m, n]) => `<li>${escapeHtml(m)} <span class="muted">(${plural(n)})</span></li>`).join("")}</ul>`;
      } else if (stats.assessed_reps) {
        details = `<p class="muted">No form issues recorded.</p>`;
      }
      return `<div class="summary-section">
        <p><strong>${escapeHtml(LABELS[key] || key)}</strong>: ${plural(stats.reps)}, ${good}</p>${details}
      </div>`;
    };

    const perExercise = Object.entries(summary.per_exercise_form || {});
    const perExerciseHtml = perExercise.length
      ? perExercise.map(exerciseHtml).join("")
      : `<p class="muted">No reps recorded.</p>`;

    const goodTile = summary.assessed_reps
      ? `${summary.good_form_reps}/${summary.assessed_reps}`
      : "—";

    el.summaryBody.innerHTML = `
      <div class="summary-grid">
        <div class="summary-tile"><p class="label">Total reps</p><p class="value">${summary.total_reps}</p></div>
        <div class="summary-tile"><p class="label">Good form</p><p class="value">${goodTile}</p></div>
        <div class="summary-tile"><p class="label">Duration</p><p class="value">${formatDuration(summary.duration_seconds)}</p></div>
      </div>
      <div class="summary-section"><p class="label">By exercise</p>${perExerciseHtml}</div>
    `;
  }

  // ------------------------------------------------------------------ loop
  async function poll() {
    if (pending) return;
    pending = true;
    try {
      const state = await api("/api/state");
      setConnection(true);
      render(state);
    } catch (error) {
      setConnection(false);
    } finally {
      pending = false;
    }
  }

  // ---------------------------------------------------------------- events
  document.querySelectorAll(".exercise-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const key = btn.dataset.exercise;
      setActiveExercise(key);
      try {
        await api("/api/exercise", { method: "POST", body: JSON.stringify({ exercise: key }) });
        lastReps = null;
        poll();
      } catch (error) {
        alert(`Could not switch exercise: ${error.message}`);
      }
    });
  });

  $("reset-btn").addEventListener("click", async () => {
    await api("/api/reset", { method: "POST" }).catch(() => {});
    lastReps = null;
    poll();
  });

  $("end-btn").addEventListener("click", async () => {
    try {
      renderSummary(await api("/api/summary"));
      el.dialog.showModal();
    } catch (error) {
      alert(`Could not load summary: ${error.message}`);
    }
  });

  $("summary-close").addEventListener("click", () => el.dialog.close());

  $("summary-new").addEventListener("click", async () => {
    await api("/api/reset", { method: "POST" }).catch(() => {});
    el.dialog.close();
    lastReps = null;
    poll();
  });

  // Video stream: start immediately; the placeholder is controlled by /api/state.
  // If the connection drops, retry with a fresh cache-busted URL.
  el.video.addEventListener("error", () => {
    setTimeout(startStream, 3000);
  });
  startStream();

  poll();
  setInterval(poll, POLL_MS);
})();
