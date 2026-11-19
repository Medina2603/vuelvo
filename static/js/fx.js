/* SelloClub micro-interactions: page entrances (Motion), stamp pops, confetti, haptics, sound. */
(function () {
  const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const M = window.Motion;

  function enter(root) {
    if (reduce || !M) return;
    const items = (root || document).querySelectorAll("[data-animate]:not([data-animated])");
    if (!items.length) return;
    items.forEach((el) => el.setAttribute("data-animated", "1"));
    M.animate(items, { opacity: [0, 1], y: [14, 0] }, { duration: 0.45, delay: M.stagger(0.05), easing: [0.22, 1, 0.36, 1] });
  }

  let confettiLoading = null;
  function loadConfetti() {
    if (window.confetti) return Promise.resolve(window.confetti);
    if (!confettiLoading) {
      confettiLoading = new Promise((resolve) => {
        const s = document.createElement("script");
        s.src = "https://cdn.jsdelivr.net/npm/canvas-confetti@1.9.3/dist/confetti.browser.min.js";
        s.onload = () => resolve(window.confetti);
        document.head.appendChild(s);
      });
    }
    return confettiLoading;
  }

  let audio;
  function beep(kind) {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const notes = kind === "reward" ? [660, 880, 1175] : kind === "error" ? [220] : [880];
      notes.forEach((freq, i) => {
        const o = audio.createOscillator();
        const g = audio.createGain();
        o.type = "sine";
        o.frequency.value = freq;
        const t = audio.currentTime + i * 0.11;
        g.gain.setValueAtTime(0.0001, t);
        g.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.18);
        o.connect(g).connect(audio.destination);
        o.start(t);
        o.stop(t + 0.2);
      });
    } catch (e) { /* audio not available */ }
  }

  window.SC = {
    enter,
    beep,
    vibrate(pattern) { if (navigator.vibrate) navigator.vibrate(pattern || 40); },
    confetti(colors) {
      if (reduce) return;
      loadConfetti().then((c) => {
        const opts = { particleCount: 90, spread: 75, startVelocity: 38, colors: colors || ["#E2572B", "#F2B544", "#2E7D5B", "#FFFFFF"] };
        c({ ...opts, origin: { x: 0.2, y: 0.7 }, angle: 60 });
        c({ ...opts, origin: { x: 0.8, y: 0.7 }, angle: 120 });
      });
    },
    pop(el) {
      if (!el) return;
      if (reduce || !M) return;
      M.animate(el, { scale: [2.2, 0.9, 1], rotate: [-25, 6, 0], opacity: [0, 1, 1] }, { duration: 0.55, easing: [0.2, 0.9, 0.3, 1.3] });
    },
    shake(el) {
      if (!el || reduce || !M) return;
      M.animate(el, { x: [0, -10, 10, -6, 6, 0] }, { duration: 0.4 });
    },
    countUp(el, to, duration) {
      if (!el) return;
      if (reduce || !M) { el.textContent = to; return; }
      const from = parseInt(el.textContent, 10) || 0;
      M.animate((p) => { el.textContent = Math.round(from + (to - from) * p).toLocaleString("es-CO"); }, { duration: duration || 0.8, easing: "ease-out" });
    },
  };

  document.addEventListener("DOMContentLoaded", () => enter(document));
  document.addEventListener("htmx:afterSwap", (e) => enter(e.target));
})();
