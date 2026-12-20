/* Session summary screen and the downloadable report. */
(() => {
  "use strict";
  const { $, EXERCISES, escapeHtml, charts, formScore, plural, setText } = FF;
  let report = null;

  const label = (key) => EXERCISES[key]?.label || key;

  function duration(seconds) {
    const s = Math.max(0, Math.round(seconds));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }

  function ring(score) {
    return `<div class="ring-wrap" data-tone="${FF.scoreTone(score)}" data-score="${score ?? 0}">
      ${charts.ringMarkup(9)}<div class="ring-center"><span>${score === null ? "--" : `${score}%`}</span></div></div>`;
  }

  function exerciseCard([key, stats]) {
    const issues = FF.rankIssues(stats.feedback_counts).slice(0, 2);
    const body = issues.length
      ? `<ul class="issues">${issues.map(([message, n]) => `<li>
          <p><strong>${escapeHtml(message.split(" - ")[0])}</strong><span>${plural(n, "rep")}</span></p>
          <p class="fix">${escapeHtml(FF.fixTip(message))}</p></li>`).join("")}</ul>`
      : `<p class="no-issues">${stats.assessed_reps
        ? `${FF.icon("check")} No form issues found` : "Form couldn't be judged from this view"}</p>`;
    return `<article class="card result">
      <div class="result-head">
        <div><h3>${escapeHtml(label(key))}</h3>
          <p class="result-reps"><b>${stats.reps}</b> ${stats.reps === 1 ? "rep" : "reps"}</p>
          <p class="result-note">${stats.assessed_reps ? `${stats.good_form_reps} of ${stats.assessed_reps} clean` : "Not judged"}</p></div>
        ${ring(formScore(stats.good_form_reps, stats.assessed_reps))}
      </div>${body}</article>`;
  }

  function timeline(log) {
    const sets = new Map();
    for (const rep of log) sets.set(rep.set, [...(sets.get(rep.set) || []), rep]);
    return [...sets].map(([number, reps]) => `<div class="set">
      <p><b>Set ${number}</b> ${escapeHtml(label(reps[0].exercise))}</p>
      <div class="chips">${reps.map(FF.workout.chipMarkup).join("")}</div></div>`).join("");
  }

  function headline(score) {
    if (score === null) return "Session complete";
    if (score >= 80) return "Strong session";
    if (score >= 50) return "Solid work";
    return score > 0 ? "Room to improve" : "Form is the next step";
  }

  function encouragement(score) {
    if (score === null) return "";
    if (score >= 80) return "Keep this standard";
    return score >= 50 ? "Over halfway there. Keep going." : "You did the reps. One fix at a time.";
  }

  function topFix(counts) {
    const [issue] = FF.rankIssues(counts);
    if (!issue) return "";
    const [message, reps] = issue;
    return `<section class="card top-fix" data-tone="warn"><span class="cue-icon">${FF.icon("flag")}</span>
      <div><h2>Top fix for next time</h2><p class="top-fix-title">${escapeHtml(message.split(" - ")[0])}</p>
        <p>${escapeHtml(FF.fixTip(message))}</p></div>
      <span class="top-fix-count">${plural(reps, "rep")}</span></section>`;
  }

  function skeleton() {
    report = null;
    $("download-btn").disabled = true;
    setText($("summary-title"), "Session summary");
    setText($("summary-date"), "Adding up your reps");
    $("summary-body").innerHTML = `<div class="stats">${`<div class="card skeleton"></div>`.repeat(3)}</div>
      <div class="results" style="--count:2">${`<div class="card skeleton tall"></div>`.repeat(2)}</div>`;
  }

  function render(data) {
    const score = formScore(data.good_form_reps, data.assessed_reps);
    // JSON keys arrive sorted by name; show exercises in the order they were done
    const order = data.rep_log.map((rep) => rep.exercise);
    const exercises = Object.entries(data.per_exercise_form)
      .sort(([a], [b]) => order.indexOf(a) - order.indexOf(b));
    const now = new Date();
    report = { generated_at: now.toISOString(), form_score_percent: score, ...data };
    $("download-btn").disabled = false;

    setText($("summary-date"), now.toLocaleString([], { dateStyle: "full", timeStyle: "short" }));
    setText($("summary-title"), data.total_reps ? headline(score) : "No reps this time");

    if (!data.total_reps) {
      $("summary-body").innerHTML = `<div class="card empty-summary">
        <p>Complete at least one full rep to see your form score and coaching tips here.</p></div>`;
      return;
    }

    const unjudged = data.assessed_reps < data.total_reps;
    const bars = exercises.map(([key, s]) => ({
      label: label(key), reps: s.reps, good: s.good_form_reps, assessed: s.assessed_reps,
    }));
    $("summary-body").innerHTML = `
      <section class="stats">
        <div class="card stat"><h2>Total reps</h2><p>${data.total_reps}</p></div>
        <div class="card stat"><h2>Duration</h2><p>${duration(data.active_seconds)}</p></div>
        <div class="card stat stat-score" data-tone="${FF.scoreTone(score)}"><h2>Form score</h2>
          <p>${score === null ? "--" : `${score}<small>%</small>`}</p>
          <span class="stat-note">${encouragement(score)}</span></div>
      </section>
      ${topFix(data.feedback_counts)}
      <section class="results" style="--count:${exercises.length}">${exercises.map(exerciseCard).join("")}</section>
      <section class="details">
        <article class="card bars-card"><div class="card-head"><h2>Reps per exercise</h2>
          <p class="legend"><span data-tone="good">Good form</span><span data-tone="warn">Needs work</span>${
            unjudged ? `<span data-tone="neutral">Not judged</span>` : ""}</p></div>
          <div class="bars">${charts.barsMarkup(bars)}</div></article>
        <article class="card sets-card"><h2>Every rep</h2><div class="sets">${timeline(data.rep_log)}</div></article>
      </section>`;

    // Let the rings paint empty first so they animate to their value
    requestAnimationFrame(() => requestAnimationFrame(() => {
      document.querySelectorAll("#summary-body .ring-wrap").forEach((node) =>
        charts.setRing(node, Number(node.dataset.score)));
    }));
  }

  function download() {
    if (!report) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `formfit-report-${report.generated_at.slice(0, 16).replace(/[:T]/g, "-")}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  FF.summary = { skeleton, render, download };
})();
