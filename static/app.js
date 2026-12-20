/* Entry point: screen flow, polling, buttons and keyboard shortcuts. */
(() => {
  "use strict";
  const { $, EXERCISES, api, setText, store, icon, toast, workout, voice } = FF;

  const POLL_MS = 200;
  const VISIBLE_MS = 1000;        // body must stay in view this long before the countdown
  const VERDICT_WAIT_MS = 1500;   // the last rep's form verdict can arrive a little late
  const KEYS = Object.keys(EXERCISES);
  const TARGETS = [5, 10, 15, 20, 0];  // 0 = free

  let screen = "start";           // start | workout | summary
  let stage = "idle";             // idle | position | countdown | active | paused | finishing | complete
  let selected = KEYS[0];
  let target = Number(store.get("target", 10));
  if (!TARGETS.includes(target)) target = 10;
  let freshSession = true;        // the next GO clears the whole session, not just the set
  let visibleSince = null;
  let targetReachedAt = 0;
  let flow = 0;                   // changes whenever the flow moves on; stale steps check it
  let epoch = 0;                  // changes on reset or pause; older poll answers are dropped
  let polling = false;
  let online = null;
  let cameraError = null;
  let streamStarted = false;

  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  // ----------------------------------------------------------------- screens
  function show(name) {
    screen = name;
    document.body.dataset.screen = name;
    for (const key of ["start", "workout", "summary"]) $(`screen-${key}`).hidden = key !== name;
    workout.run(name === "workout");
    updatePresentation();
    scrollTo(0, 0);
    if (name === "summary") $("summary-title").focus({ preventScroll: true });
  }

  function setStage(name) {
    stage = name;
    flow += 1;
    document.body.dataset.stage = name;
    for (const id of ["position", "countdown", "paused", "complete"]) $(id).hidden = name !== id;
    if (name !== "active") $("hint").hidden = true;
    const paused = name === "paused";
    $("pause-btn").innerHTML = `${icon(paused ? "play" : "pause")}${paused ? "Resume" : "Pause"}`;
    $("pause-btn").disabled = name !== "active" && !paused;
    $("reset-btn").disabled = !["active", "paused", "complete"].includes(name);
    return flow;
  }

  // ------------------------------------------------------------ start screen
  const moveArt = {};
  $("cards").innerHTML = KEYS.map((key, i) => {
    const info = EXERCISES[key];
    return `<button type="button" class="exercise-card" role="radio" data-exercise="${key}" aria-checked="false">
      <span class="card-top"><span class="view-chip">Best view: ${info.view}</span><kbd>${i + 1}</kbd></span>
      <svg class="art" aria-hidden="true"></svg>
      <span class="card-name">${info.label}</span>
      <span class="card-muscles">${info.muscles}</span>
      <span class="card-tip">${info.tip}</span></button>`;
  }).join("");
  document.querySelectorAll(".exercise-card").forEach((card) => {
    const key = card.dataset.exercise;
    moveArt[key] = FF.art.mount(card.querySelector(".art"), key);
    card.addEventListener("click", () => select(key));
  });

  function select(key) {
    if (key !== selected) moveArt[selected]();
    selected = key;
    document.querySelectorAll(".exercise-card").forEach((card) => {
      const on = card.dataset.exercise === key;
      card.setAttribute("aria-checked", on);
      card.tabIndex = on ? 0 : -1;
    });
    document.querySelectorAll(".switch-btn").forEach((b) =>
      b.setAttribute("aria-pressed", b.dataset.exercise === key));
    setText($("start-name"), EXERCISES[key].label);
  }

  function chooseTarget(value) {
    target = value;
    store.set("target", value);
    $("targets").style.setProperty("--index", TARGETS.indexOf(value));
    document.querySelectorAll("#targets button").forEach((b) => {
      const on = Number(b.dataset.target) === value;
      b.setAttribute("aria-checked", on);
      b.tabIndex = on ? 0 : -1;
    });
  }

  /* Arrow keys move inside a radio group, as screen-reader users expect. */
  function arrowKeys(group) {
    group.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const items = [...group.querySelectorAll("[role=radio]")];
      const next = items[(items.indexOf(document.activeElement) + step + items.length) % items.length];
      next.click();
      next.focus();
    });
  }

  // The selected card performs its rep
  function animateArt(now) {
    if (screen === "start" && !FF.reducedMotion.matches) moveArt[selected]((1 - Math.cos(now / 560)) / 2);
    requestAnimationFrame(animateArt);
  }

  // ------------------------------------------------------------ workout flow
  /* Positioning check, then countdown, then a clean set. */
  async function prepare(key) {
    select(key);
    workout.begin(key, target);
    const info = EXERCISES[key];
    $("position-figure").innerHTML = FF.art.silhouette(key);
    setText($("position-view"), `Best view: ${info.view}`);
    setText($("position-text"), info.guide);
    $("position").classList.remove("seen");
    visibleSince = null;
    voice.stop();
    const mine = setStage("position");
    if (screen !== "workout") show("workout");
    epoch += 1;
    try {
      // Paused: movements while getting into position must not count as reps
      await api("/api/exercise", { exercise: key, paused: true });
      epoch += 1;
    } catch (error) {
      if (mine === flow) serverProblem(error);
    }
  }

  async function countdown() {
    const mine = setStage("countdown");
    const number = $("countdown-number");
    for (const step of ["3", "2", "1", "GO"]) {
      setText(number, step);
      number.classList.toggle("go", step === "GO");
      voice.say(step === "GO" ? "Go" : step);
      FF.animate(number, [
        { transform: "scale(1.9)", opacity: 0 }, { transform: "scale(1)", opacity: 1, offset: 0.3 },
        { transform: "scale(.94)", opacity: 1, offset: 0.8 }, { transform: "scale(.7)", opacity: 0 },
      ], { duration: 850 });
      if (step === "GO") break;
      await wait(840);
      if (mine !== flow) return;
    }
    // A clean start: both calls also resume counting
    try {
      await (freshSession ? api("/api/reset", {}) : api("/api/exercise", { exercise: selected }));
    } catch (error) {
      if (mine !== flow) return;
      serverProblem(error);
      setStage("idle");
      show("start");
      return;
    }
    epoch += 1;
    if (mine !== flow) return;
    freshSession = false;
    await wait(500);
    if (mine === flow) setStage("active");
  }

  async function setPaused(paused) {
    const mine = setStage(paused ? "paused" : "active");
    voice.stop();
    epoch += 1;
    try {
      await api("/api/pause", { paused });
      epoch += 1;
    } catch (error) {
      if (mine !== flow) return;
      setStage(paused ? "active" : "paused");
      serverProblem(error);
    }
  }

  function checkTarget(state) {
    if (stage === "active" && target && state.rep_count >= target) {
      setStage("finishing");
      targetReachedAt = performance.now();
    }
    if (stage !== "finishing") return;
    const last = state.rep_history[target - 1];
    if (last?.good === null && performance.now() - targetReachedAt < VERDICT_WAIT_MS) return;

    const judged = state.rep_history.filter((r) => r.good !== null);
    const score = FF.formScore(judged.filter((r) => r.good).length, judged.length);
    const result = `${state.rep_count} reps${score === null ? "" : `, ${score}% good form`}`;
    setStage("complete");
    setText($("complete-text"), result);
    voice.say("Set complete");
    if (FF.scoreTone(score) === "good") FF.confetti();
    workout.finish(state.rep_history);
    api("/api/pause", { paused: true }).catch(() => {});
  }

  function endSession() {
    if (screen !== "workout") return;
    setStage("idle");
    voice.stop();
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    if (freshSession) {  // ended before the first GO: nothing to summarise
      show("start");
      return;
    }
    FF.summary.skeleton();
    show("summary");
    loadSummary();
  }

  async function loadSummary() {
    const mine = flow;
    try {
      await api("/api/pause", { paused: true });
      const data = await api("/api/summary");
      if (mine === flow) FF.summary.render(data);
    } catch (error) {
      if (mine !== flow) return;
      toast({ id: "summary", tone: "bad", title: "Couldn't load your summary", text: error.message, duration: 0,
        action: { label: "Retry", run: () => { FF.dismissToast("summary"); loadSummary(); } } });
    }
  }

  function newSession() {
    setStage("idle");
    freshSession = true;
    FF.dismissToast("summary");
    api("/api/reset", {}).catch(serverProblem);
    show("start");
  }

  // ------------------------------------------------------- camera and server
  function serverProblem(error) {
    toast({ id: "server", tone: "bad", title: "FormFit didn't respond", text: error.message });
  }

  function retryCamera() {
    FF.dismissToast("camera");
    api("/api/camera/retry", {}).then(() => { cameraError = null; }, serverProblem);
  }

  function setStatus(tone, text) {
    $("status").dataset.tone = tone;
    setText($("status-text"), text);
  }

  function showPlaceholder(text) {
    $("video-placeholder").hidden = text === null;
    if (text !== null) setText($("placeholder-text"), text);
  }

  function startStream() {
    // Cache-busting query so the browser never reuses a finished stream
    $("video").src = `${$("video").dataset.src}?t=${Date.now()}`;
    streamStarted = true;
  }

  function updateCamera(state) {
    const error = state.camera_error;
    const live = !error && state.camera_running !== false && state.fps > 0;
    if (error && error !== cameraError) {
      toast({ id: "camera", tone: "bad", title: "Camera problem", text: error, duration: 0,
        action: { label: "Retry", run: retryCamera } });
    } else if (!error && cameraError) {
      FF.dismissToast("camera");
    }
    cameraError = error;
    if (error) streamStarted = false;
    else if (live && !streamStarted) startStream();

    showPlaceholder(live ? null : error ? "Camera unavailable" : "Starting camera");
    $("hud-live").classList.toggle("on", live);
    setText($("hud-live-text"), live ? "Live" : "Offline");
    if (live) setStatus("good", "Camera ready");
    else if (error) setStatus("bad", "Camera problem");
    else setStatus("neutral", "Starting camera");
    return live;
  }

  // ----------------------------------------------------------------- polling
  function handle(state) {
    const live = updateCamera(state);
    if (screen !== "workout" || state.exercise !== selected) return;
    if (live) workout.render(state, ["active", "paused", "finishing"].includes(stage));
    else if (stage === "active") workout.offline();

    if (stage === "position") {
      const seen = live && state.landmarks_visible;
      $("position").classList.toggle("seen", seen);
      if (!seen) visibleSince = null;
      else if (visibleSince === null) visibleSince = performance.now();
      else if (performance.now() - visibleSince >= VISIBLE_MS) countdown();
    }
    checkTarget(state);
  }

  async function poll() {
    if (polling) return;
    polling = true;
    const asked = epoch;
    let state = null;
    try {
      state = await api("/api/state");
      if (online === false) FF.dismissToast("offline");
      online = true;
    } catch {
      if (online !== false) {
        toast({ id: "offline", tone: "bad", title: "Lost connection to FormFit",
          text: "Check that app.py is still running. This page reconnects by itself.", duration: 0 });
      }
      online = false;
      streamStarted = false;
      setStatus("bad", "Server offline");
      showPlaceholder("Waiting for FormFit");
    } finally {
      polling = false;
    }
    if (state && asked === epoch) handle(state);
  }

  // ------------------------------------------------------------ presentation
  function updatePresentation() {
    document.body.classList.toggle("present", screen === "workout" && !!document.fullscreenElement);
  }
  function toggleFullscreen() {
    const change = document.fullscreenElement
      ? document.exitFullscreen() : document.documentElement.requestFullscreen();
    change.catch(() => toast({ title: "Fullscreen isn't available here" }));
  }

  function toggleMute() { voice.toggle(); renderMute(); }
  function renderMute() {
    const button = $("mute-btn");
    button.innerHTML = icon(voice.muted ? "mute" : "sound");
    button.setAttribute("aria-pressed", voice.muted);
    button.setAttribute("aria-label", "Mute voice coach");
    button.title = `${voice.muted ? "Unmute" : "Mute"} voice coach (M)`;
  }

  // ----------------------------------------------------------------- actions
  const restartSet = () => prepare(selected);

  function chooseExercise(key) {
    if (screen === "start") select(key);
    else if (screen === "workout" && key !== selected) prepare(key);
  }

  function primaryAction() {
    if (screen === "start") restartSet();
    else if (screen !== "workout") return;
    else if (stage === "position") countdown();
    else if (stage === "active") setPaused(true);
    else if (stage === "paused") setPaused(false);
    else if (stage === "complete") restartSet();
  }

  const clicks = {
    "start-btn": restartSet, "next-btn": restartSet, "reset-btn": restartSet,
    "skip-btn": countdown, "pause-btn": primaryAction, "resume-btn": primaryAction,
    "finish-btn": endSession, "end-btn": endSession, "new-btn": newSession,
    "download-btn": FF.summary.download, "print-btn": () => window.print(),
    "mute-btn": toggleMute, "full-btn": toggleFullscreen, "help-btn": () => $("help").showModal(),
  };
  for (const [id, run] of Object.entries(clicks)) $(id).addEventListener("click", () => run());
  document.querySelectorAll(".switch-btn").forEach((b) =>
    b.addEventListener("click", () => chooseExercise(b.dataset.exercise)));
  document.querySelectorAll("#targets button").forEach((b) =>
    b.addEventListener("click", () => chooseTarget(Number(b.dataset.target))));
  arrowKeys($("cards"));
  arrowKeys($("targets"));

  document.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey || event.repeat || $("help").open) return;
    const key = event.key.toLowerCase();
    if (key === " ") {
      // Buttons reached with Tab keep their normal Space behaviour
      const focused = document.activeElement;
      if (focused?.matches("button:focus-visible:not([role=radio])")) return;
      event.preventDefault();
      focused?.blur?.();
      primaryAction();
    } else if (/^[1-4]$/.test(key)) chooseExercise(KEYS[key - 1]);
    else if (key === "r" && screen === "workout" && !$("reset-btn").disabled) restartSet();
    else if (key === "m") toggleMute();
    else if (key === "f") toggleFullscreen();
    else if (key === "?") $("help").showModal();
    else if (key === "escape" && !document.fullscreenElement) endSession();
  });

  // One shared tooltip for rep chips, so a scrolling row never clips it
  function showTip(event) {
    const chip = event.target.closest?.("[data-tip]");
    const tip = $("tooltip");
    tip.hidden = !chip;
    if (!chip) return;
    tip.textContent = chip.dataset.tip;
    const box = chip.getBoundingClientRect();
    const half = tip.offsetWidth / 2 + 8;
    tip.style.left = `${Math.max(half, Math.min(innerWidth - half, box.left + box.width / 2))}px`;
    tip.style.top = `${box.top - 10}px`;
  }
  document.addEventListener("pointerover", showTip);
  document.addEventListener("focusin", showTip);
  document.addEventListener("fullscreenchange", updatePresentation);
  $("video").addEventListener("error", () => { streamStarted = false; });

  select(selected);
  chooseTarget(target);
  renderMute();
  setStage("idle");
  requestAnimationFrame(animateArt);
  poll();
  setInterval(poll, POLL_MS);
})();
