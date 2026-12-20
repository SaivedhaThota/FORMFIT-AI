/* Shared helpers and exercise content. Every file adds to the global FF object. */
window.FF = (() => {
  "use strict";

  const EXERCISES = {
    squat: {
      label: "Squat", view: "Side", joint: "Knee", muscles: "Quads · Glutes · Core",
      tip: "Sit back and keep your chest proud.",
      phases: ["Standing", "Lowering", "Bottom", "Returning"],
      guide: "Turn side-on and step back until your whole body fits",
    },
    pushup: {
      label: "Push-up", view: "Side", joint: "Elbow", muscles: "Chest · Triceps · Core",
      tip: "One straight line from head to heels.",
      phases: ["Up", "Lowering", "Bottom", "Returning"],
      guide: "Turn side-on and get into a plank that fits the frame",
    },
    bicep_curl: {
      label: "Bicep Curl", view: "Side", joint: "Elbow", muscles: "Biceps · Forearms",
      tip: "Pin your elbows and lift without swinging.",
      phases: ["Extended", "Curling", "Contracted", "Returning"],
      guide: "Turn side-on and step back until your whole body fits",
    },
    lunge: {
      label: "Lunge", view: "Side", joint: "Knee", muscles: "Quads · Glutes · Hamstrings",
      tip: "Drop straight down, front knee over ankle.",
      phases: ["Standing", "Lowering", "Bottom", "Returning"],
      guide: "Turn side-on and step back until your whole body fits",
    },
  };

  // Form-checker message -> [spoken cue, one-line fix for the summary]
  const CUES = {
    "Go lower - aim for thighs parallel to the floor":
      ["Go lower", "Sit back as if onto a low chair, and pause for a second at the bottom."],
    "Push your knees outward":
      ["Knees out", "Press your knees out over your little toes, all the way down and up."],
    "Keep your chest up and back straight":
      ["Chest up", "Pick a spot at eye level and keep looking at it through the whole rep."],
    "Keep both legs balanced":
      ["Stay balanced", "Spread your weight evenly over both feet before you lower."],
    "Lift your hips - keep your body in a straight line":
      ["Lift your hips", "Squeeze your glutes and brace your core before each rep."],
    "Lower your hips - keep your body in a straight line":
      ["Lower your hips", "Walk your feet back a little until your body forms one line."],
    "Go lower - bend your elbows to about 90 degrees":
      ["Go lower", "Lower until your elbows are square. Try an incline if that is too hard."],
    "Fully extend your arms at the top":
      ["Extend your arms", "Push the floor away and straighten your arms to finish each rep."],
    "Curl all the way up":
      ["Curl higher", "Bring your hands up to your shoulders, with a lighter weight if needed."],
    "Fully straighten your arm at the bottom":
      ["Straighten your arm", "Lower slowly until your arm hangs straight before the next curl."],
    "Keep your elbow close to your side":
      ["Elbows in", "Imagine holding a towel between your elbow and your ribs."],
    "Keep your body still - don't swing":
      ["Don't swing", "Stand tall, brace your core, and use a lighter weight if you need to."],
    "Go lower - bend your front knee to about 90 degrees":
      ["Go lower", "Drop your back knee straight down towards the floor."],
    "Keep your front knee behind your toes":
      ["Knee back", "Take a longer step and keep your weight on your front heel."],
  };

  const $ = (id) => document.getElementById(id);

  const escapeHtml = (text) => String(text).replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[c]);

  const icon = (name, cls = "") =>
    `<svg class="icon ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

  async function api(path, body) {
    const options = { cache: "no-store" };
    if (body !== undefined) {
      options.method = "POST";
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
    return data;
  }

  /* Write to the DOM only when the value changed. */
  function setText(node, text) {
    const value = String(text);
    if (node.textContent !== value) node.textContent = value;
  }

  const store = {
    get(key, fallback) {
      try { return localStorage.getItem(`formfit.${key}`) ?? fallback; } catch { return fallback; }
    },
    set(key, value) {
      try { localStorage.setItem(`formfit.${key}`, value); } catch { /* private mode */ }
    },
  };

  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

  /* Restart a Web Animation without forcing a layout. */
  function animate(node, frames, options) {
    if (reducedMotion.matches) return;
    node.animate(frames, { duration: 300, easing: "cubic-bezier(.2,.9,.25,1)", ...options });
  }

  /* Good reps as a % of judged reps, or null when nothing has been judged. */
  function formScore(good, assessed) {
    return assessed ? Math.round((100 * good) / assessed) : null;
  }

  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const shortCue = (message) => (CUES[message] || [message.split(" - ")[0]])[0];
  const fixTip = (message) => (CUES[message] || [0, "Slow down and focus on this for your next set."])[1];
  /* Never red: a low form score is something to work on, not an error. */
  const scoreTone = (score) => (score === null ? "neutral" : score >= 80 ? "good" : "warn");

  /* Issues of a {message: reps} object as [message, reps], most common first. */
  const rankIssues = (counts) => Object.entries(counts).sort((a, b) => b[1] - a[1]);

  return {
    EXERCISES, $, escapeHtml, icon, api, setText, store, reducedMotion, animate,
    formScore, plural, shortCue, fixTip, scoreTone, rankIssues,
  };
})();
