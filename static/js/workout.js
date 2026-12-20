/* Workout screen: turns /api/state into the live view. Flow control lives in app.js. */
(() => {
  "use strict";
  const { $, EXERCISES, setText, icon, escapeHtml, animate, charts, formScore, shortCue } = FF;

  const BADGES = {
    good: ["Good", "good", "check"],
    warning: ["Check form", "warn", "alert"],
    ready: ["Ready", "neutral", "ready"],
    not_visible: ["Not visible", "off", "eye"],
    paused: ["Paused", "neutral", "pause"],
    clean: ["Good", "good", "check"],
    improve: ["Needs work", "warn", "alert"],
    done: ["Not judged", "neutral", "info"],
  };

  $("rep-ring").insertAdjacentHTML("afterbegin", charts.ringMarkup(6));
  $("score-ring").insertAdjacentHTML("afterbegin", charts.ringMarkup(8));
  const gauge = charts.createGauge($("gauge"));
  const spark = charts.createSparkline($("chart"));

  let exercise = null;
  let target = 0;
  let reps = 0;
  let cueKey = "";
  let chipsKey = null;
  let chipCount = 0;
  let shownWarnings = new Set();
  let spokenVerdicts = 0;
  let angleGoal = null;     // latest angle from the server, null when there is none
  let angleKnown = false;   // a reading arrived in this set, so there is a value to hold
  let angleLive = false;
  let holdReason = "";      // why readings stopped: shown while the last value is held
  let chartClock = 0;       // runs only while readings arrive, so the trace never empties
  let angleShown = 170;     // eased value used by the needle, number and chart
  let goalKey = "";
  let running = false;
  let lastFrame = 0;
  let lastDraw = 0;

  // ------------------------------------------------------------------ set-up
  function begin(key, targetReps) {
    exercise = key;
    target = targetReps;
    const info = EXERCISES[key];
    setText($("hud-exercise"), info.label);
    setText($("gauge-title"), `${info.joint} angle`);
    setText($("rep-target"), target ? `of ${target} reps` : "reps");
    $("stepper").innerHTML = info.phases.map((p) => `<li><i></i><span>${p}</span></li>`).join("")
      + `<li class="stepper-dot" aria-hidden="true"></li>`;
    clearSet();
  }

  function clearSet() {
    reps = 0;
    chipsKey = null;
    chipCount = 0;
    cueKey = "";
    shownWarnings = new Set();
    spokenVerdicts = 0;
    angleGoal = null;
    angleKnown = false;
    spark.clear();
    setText($("rep-count"), 0);
    charts.setRing($("rep-ring"), 0);
    setPhase(0);
    renderChips([]);
    renderScore([]);
    showCue("ready", "Get set", "Your first rep starts when you move");
  }

  // ------------------------------------------------------------------ pieces
  function setPhase(index) {
    const stepper = $("stepper");
    const value = index === null ? "none" : String(index);
    if (stepper.dataset.active === value) return;
    stepper.dataset.active = value;
    stepper.querySelectorAll("li:not(.stepper-dot)").forEach((li, i) => {
      li.classList.toggle("active", i === index);
      if (i === index) li.setAttribute("aria-current", "step");
      else li.removeAttribute("aria-current");
    });
    if (index !== null) stepper.style.setProperty("--step", index);
  }

  function phaseIndex(state) {
    if (!state.movement_phase) return null;
    const phases = EXERCISES[exercise].phases.map((p) => p.toLowerCase());
    const index = phases.indexOf(state.movement_phase.toLowerCase());
    // The squat analyzer reports its bottom as "Lowering" plus bottom_reached
    if (index === 1 && state.bottom_reached) return 2;
    return index < 0 ? null : index;
  }

  function viewStatus(state, phase) {
    if (state.paused) return "paused";
    if (state.landmarks_visible === false) return "not_visible";
    if (phase === 0 || state.form_status === "unavailable") return "ready";
    return state.form_status === "warning" ? "warning" : "good";
  }

  function showCue(status, title, text) {
    const key = `${status}|${title}|${text}`;
    if (key === cueKey) return;
    cueKey = key;
    const [badge, tone, iconName] = BADGES[status];
    $("cue").dataset.tone = tone;
    setText($("badge"), badge);
    $("cue-icon").innerHTML = icon(iconName);
    setText($("cue-title"), title);
    setText($("cue-text"), text);
    $("cue-title").classList.toggle("long", title.length > 22);
    animate($("cue-inner"), [
      { transform: "translateX(24px)", opacity: 0 }, { transform: "none", opacity: 1 },
    ]);
  }

  const cueList = (messages) => messages.map(shortCue).join(", ").toLowerCase();

  function updateCue(state, status, history) {
    const messages = state.feedback_messages || [];
    if (status === "warning") {
      const [first, ...rest] = messages;
      const detail = first.includes(" - ") ? first.split(" - ")[1] : first;
      const text = rest.length ? `Also: ${cueList(rest)}` : detail[0].toUpperCase() + detail.slice(1);
      return showCue(status, shortCue(first), text);
    }
    if (status === "good") return showCue(status, "Great form!", "Keep that pace");
    if (status === "paused") return showCue(status, "Paused", "Reps don't count until you resume");
    if (status === "not_visible") return showCue(status, "Step back", "We can't see your full body");

    const last = history[history.length - 1];
    let note = "Your first rep starts when you move";
    if (state.form_status === "unavailable") note = messages[0] || "Form can't be judged from this view";
    else if (last?.good === true) note = `Rep ${last.rep} was clean`;
    else if (last?.good === false) note = `Rep ${last.rep}: ${cueList(last.messages)}`;
    else if (last) note = `Rep ${last.rep} counted`;
    return showCue("ready", last ? `Ready for rep ${last.rep + 1}` : "Ready", note);
  }

  function chipMarkup(rep) {
    const tone = rep.good === true ? "good" : rep.good === false ? "warn" : "neutral";
    const verdict = rep.good === true ? "Good form"
      : rep.good === false ? rep.messages.join(". ") : "Form not judged";
    const label = escapeHtml(`Rep ${rep.rep}: ${verdict}`);
    return `<button type="button" class="chip" data-tone="${tone}" data-tip="${label}" aria-label="${label}">${rep.rep}</button>`;
  }

  function renderChips(history) {
    const key = history.map((r) => `${r.rep}${r.good}`).join();
    if (key === chipsKey) return;
    chipsKey = key;
    const grew = history.length > chipCount;
    chipCount = history.length;
    const empty = Array.from({ length: Math.max(0, target - history.length) },
      (_, i) => `<span class="chip empty" aria-hidden="true">${history.length + i + 1}</span>`);
    const box = $("chips");
    box.innerHTML = history.map(chipMarkup).join("") + empty.join("")
      || `<p class="chips-empty">Your reps will appear here</p>`;
    if (grew) {
      animate(box.querySelectorAll("button.chip")[history.length - 1],
        [{ transform: "scale(.3)", opacity: 0 }, { transform: "none", opacity: 1 }]);
      if (!target) box.scrollTop = box.scrollHeight;
    }
  }

  function renderScore(history) {
    const judged = history.filter((r) => r.good !== null);
    const good = judged.filter((r) => r.good).length;
    const score = formScore(good, judged.length);
    setText($("score"), score === null ? "--" : `${score}%`);
    setText($("score-note"), score === null ? "Judged after each rep" : `${good} of ${judged.length} reps clean`);
    charts.setRing($("score-ring"), score, FF.scoreTone(score));
  }

  function coach(state, status, history) {
    if (state.rep_count > reps) {
      if (!target || state.rep_count < target) FF.voice.say(String(state.rep_count));
      animate($("rep-count"), [
        { transform: "perspective(400px) rotateX(-80deg) scale(.7)", opacity: 0 },
        { transform: "perspective(400px) rotateX(12deg) scale(1.15)", opacity: 1, offset: 0.6 },
        { transform: "none", opacity: 1 },
      ], { duration: 520 });
    }
    // Live warnings: speak each one when it appears
    const warnings = status === "warning" ? state.feedback_messages : [];
    for (const message of warnings) {
      if (!shownWarnings.has(message)) FF.voice.cue(shortCue(message));
    }
    shownWarnings = new Set(warnings);
    // Faults only known once the rep is judged, such as an incomplete lock-out
    const judged = history.filter((r) => r.good !== null);
    if (judged.length > spokenVerdicts) {
      spokenVerdicts = judged.length;
      const latest = judged[judged.length - 1];
      if (latest.good === false && latest.messages.length) FF.voice.cue(shortCue(latest.messages[0]));
    }
  }

  function setGoal({ target: goal, lockout }) {
    const key = `${goal}|${lockout}`;
    if (key === goalKey) return;
    goalKey = key;
    gauge.setTarget({ target: goal, lockout });
    spark.setTarget(goal);
    setText($("gauge-note"), `Bend to ${goal}° or less${lockout ? `, then past ${lockout}°` : ""}`);
  }

  /* The card after the last rep sums up the whole set. */
  function finish(history) {
    const judged = history.filter((r) => r.good !== null);
    const good = judged.filter((r) => r.good).length;
    const score = formScore(good, judged.length);
    if (score === null) {
      showCue("done", "Set done", "Form couldn't be judged from this view");
      return;
    }
    const clean = `${good} of ${judged.length} reps clean`;
    if (FF.scoreTone(score) === "good") {
      showCue("clean", "Clean set!", clean);
      return;
    }
    const counts = {};
    for (const message of judged.filter((r) => !r.good).flatMap((r) => r.messages)) {
      counts[message] = (counts[message] || 0) + 1;
    }
    const [message] = FF.rankIssues(counts)[0];
    showCue("improve", `Set done \u2014 focus on: ${shortCue(message).toLowerCase()}`, clean);
  }

  // ------------------------------------------------------------------ render
  /* live = a set is under way; otherwise only the camera-related parts update. */
  function render(state, live) {
    const phase = phaseIndex(state);
    const status = viewStatus(state, phase);

    const stage = $("stage");
    const glow = state.landmarks_visible === false ? "hidden" : live ? status : "ready";
    if (stage.dataset.state !== glow) stage.dataset.state = glow;
    setText($("hud-fps"), state.fps ? `${Math.round(state.fps)} fps` : "-- fps");
    setGoal(state.angle_target);
    angleGoal = state.primary_angle;
    holdReason = state.paused ? "Paused" : "Not visible";
    if (!live) return;

    const history = state.rep_history;
    $("hint").hidden = status !== "not_visible" || !$("video-placeholder").hidden;
    setPhase(phase);
    coach(state, status, history);
    reps = state.rep_count;
    setText($("rep-count"), reps);
    charts.setRing($("rep-ring"), target ? (100 * reps) / target : reps ? 100 : 0);
    renderChips(history);
    renderScore(history);
    updateCue(state, status, history);
  }

  // --------------------------------------------------------- animation frame
  function frame(now) {
    if (!running) return;
    requestAnimationFrame(frame);
    const dt = Math.max(0, Math.min(100, now - lastFrame));
    lastFrame = now;
    const visible = angleGoal !== null;
    if (visible) {
      // Jump to the first reading after a break instead of drawing a ramp to it
      if (!angleLive) angleShown = angleGoal;
      angleShown += (angleGoal - angleShown) * (1 - Math.exp(-dt / 110));
      chartClock += dt;
      angleKnown = true;
    } else if (angleLive) {
      spark.push(chartClock, null);
    }
    angleLive = visible;
    if (now - lastDraw < 30) return;  // ~30 fps is smooth for the needle and chart
    lastDraw = now;
    const held = angleKnown && !visible;  // keep the last reading, dimmed and labelled
    gauge.setAngle(angleShown);
    gauge.setActive(angleKnown);
    setText($("angle"), angleKnown ? Math.round(angleShown) : "--");
    for (const id of ["gauge", "chart"]) {
      $(`${id}-card`).classList.toggle("held", held);
      $(`${id}-hold`).hidden = !held;
      if (held) setText($(`${id}-hold`), holdReason);
    }
    if (visible) spark.push(chartClock, angleShown);
    spark.draw(chartClock);
  }

  FF.workout = {
    begin, render, finish, chipMarkup,
    /* No camera picture: the last state is stale, so don't coach from it. */
    offline() {
      angleGoal = null;
      holdReason = "No camera";
      $("stage").dataset.state = "hidden";
      $("hint").hidden = true;
      setPhase(null);
      showCue("not_visible", "No camera picture", "Your reps so far are safe");
    },
    run(on) {
      const start = on && !running;
      running = on;
      if (start) {
        lastFrame = performance.now();
        requestAnimationFrame(frame);
      }
    },
  };
})();
