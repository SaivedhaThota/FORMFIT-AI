/* Voice coach on the browser's speechSynthesis. */
(() => {
  "use strict";
  const COOLDOWN_MS = 4000;
  const synth = window.speechSynthesis;
  const lastSpoken = new Map();
  let muted = FF.store.get("muted", "0") === "1";
  let voice = null;

  function pickVoice() {
    // On-device voices only need the OS; some browser voices need the internet
    const voices = synth.getVoices().filter((v) => v.lang.startsWith("en"));
    voice = voices.find((v) => v.localService && v.default) || voices.find((v) => v.localService)
      || null;
  }
  if (synth) {
    pickVoice();
    synth.addEventListener?.("voiceschanged", pickVoice);
  }

  function speak(text, interrupt) {
    if (!synth || muted) return;
    if (interrupt) synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    if (voice) utterance.voice = voice;
    utterance.lang = "en-US";
    utterance.rate = 1.08;
    synth.speak(utterance);
  }

  FF.voice = {
    get muted() { return muted; },
    /* Rep numbers and announcements: said at once, replacing any queued cue. */
    say(text) { speak(text, true); },
    /* Coaching cue: the same cue is never repeated within 4 s. */
    cue(text) {
      const now = performance.now();
      if (now - (lastSpoken.get(text) ?? -Infinity) < COOLDOWN_MS) return;
      if (synth?.pending) return;  // don't build up a backlog of stale cues
      lastSpoken.set(text, now);
      speak(text, false);
    },
    stop() { synth?.cancel(); },
    toggle() {
      muted = !muted;
      FF.store.set("muted", muted ? "1" : "0");
      if (muted) synth?.cancel(); else speak("Voice coach on", true);
      return muted;
    },
  };
})();
