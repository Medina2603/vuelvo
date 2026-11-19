/* Vuelvo micro-interactions: page entrances (Motion), stamp pops, confetti, haptics, sound. */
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
        const opts = { particleCount: 90, spread: 75, startVelocity: 38, colors: colors || ["#004D40", "#D4AF37", "#2E7D5B", "#FFFFFF"] };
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
      const fmt = (n) => Math.round(n).toLocaleString("es-CO");
      if (reduce) { el.textContent = fmt(to); return; }
      const ms = (duration || 0.8) * 1000;
      const t0 = performance.now();
      const tick = (now) => {
        const p = Math.min(1, (now - t0) / ms);
        el.textContent = fmt(to * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    },
  };

  function reveal() {
    const els = document.querySelectorAll("[data-reveal]");
    if (reduce || !M || !M.inView) { els.forEach((el) => (el.style.opacity = 1)); return; }
    els.forEach((el) => {
      el.style.opacity = 0;
      const dir = el.dataset.reveal || "up";
      const from = dir === "left" ? { x: [-40, 0] } : dir === "right" ? { x: [40, 0] } : dir === "zoom" ? { scale: [0.92, 1] } : { y: [36, 0] };
      M.inView(el, () => {
        M.animate(el, { opacity: [0, 1], ...from }, { duration: 0.7, easing: [0.22, 1, 0.36, 1], delay: +(el.dataset.delay || 0) });
      }, { margin: "0px 0px -12% 0px" });
    });
  }

  // WhatsApp links: <a data-wa-phone="57300..." data-wa-text="..."> or data-wa-text-from="#selector".
  // Desktop opens WhatsApp Web (no app install needed); phones open the WhatsApp app.
  function waUrl(phone, text) {
    const mobile = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
    const t = encodeURIComponent(text || "");
    const p = phone ? `phone=${phone}&` : "";
    return mobile
      ? `https://api.whatsapp.com/send?${p}text=${t}`
      : `https://web.whatsapp.com/send?${p}text=${t}`;
  }
  document.addEventListener("click", (e) => {
    const a = e.target.closest("[data-wa-phone], [data-wa-text]");
    if (!a) return;
    e.preventDefault();
    const src = a.dataset.waTextFrom ? document.querySelector(a.dataset.waTextFrom) : null;
    const text = src ? (src.value !== undefined && src.tagName !== "PRE" ? src.value : src.innerText) : a.dataset.waText;
    window.open(waUrl(a.dataset.waPhone, text), "_blank", "noopener");
  });

  document.addEventListener("DOMContentLoaded", () => { enter(document); reveal(); });
  document.addEventListener("htmx:afterSwap", (e) => enter(e.target));
})();
