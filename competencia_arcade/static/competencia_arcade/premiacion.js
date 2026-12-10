"use strict";
(() => {
  const stage = document.querySelector("[data-podium-stage]");
  if (!stage || typeof Element.prototype.animate !== "function") return;
  const layer = stage.querySelector("[data-confetti]");
  const replay = document.querySelector("[data-replay]");
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
  const running = new Set();
  const palette = ["#e1bd77", "#b9c2b4", "#c39d82", "#f0dcc1", "#b193df"];

  function clear() {
    for (const motion of running) motion.cancel();
    running.clear();
    layer.replaceChildren();
  }

  function track(motion, cleanup) {
    running.add(motion);
    const done = () => { running.delete(motion); if (cleanup) cleanup(); };
    motion.finished.then(done, done);
  }

  function celebrate() {
    clear();
    if (reduced.matches || document.hidden) return;
    const height = stage.clientHeight;
    for (const step of stage.querySelectorAll(".podium-position")) {
      const delay = step.classList.contains("position-1") ? 230 : step.classList.contains("position-2") ? 100 : 0;
      track(step.animate([
        {opacity: .68, transform: "translateY(13px)"},
        {opacity: 1, transform: "translateY(0)"}
      ], {duration: 410, delay, easing: "cubic-bezier(.19,.85,.35,1)"}));
    }

    const count = stage.clientWidth < 450 ? 23 : 36;
    const fragment = document.createDocumentFragment();
    const entries = [];
    for (let i = 0; i < count; i++) {
      const node = document.createElement("span");
      const x = 2 + (i + Math.random() * .8) * 96 / count;
      node.className = "confetti-piece";
      node.style.setProperty("--x", x + "%");
      node.style.setProperty("--w", (3 + i % 4) + "px");
      node.style.setProperty("--h", (5 + i % 6) + "px");
      node.style.setProperty("--paint", palette[i % palette.length]);
      fragment.append(node);
      const shift = Math.round((Math.random() - .5) * 140);
      entries.push({node, shift, angle: (i % 2 ? 1 : -1) * (230 + i % 5 * 47)});
    }
    layer.append(fragment);
    for (const [i, item] of entries.entries()) {
      const a = item.node.animate([
        {opacity: 0, transform: "translate3d(0, -12px, 0) rotate(0deg)"},
        {offset: .21, opacity: .88, transform: "translate3d(" + (item.shift * .18) + "px, " + (height * .17) + "px, 0) rotate(" + (item.angle * .2) + "deg)"},
        {offset: .72, opacity: .75, transform: "translate3d(" + (item.shift * .8) + "px, " + (height * .65) + "px, 0) rotate(" + (item.angle * .74) + "deg)"},
        {opacity: 0, transform: "translate3d(" + item.shift + "px, " + (height + 25) + "px, 0) rotate(" + item.angle + "deg)"}
      ], {duration: 1150 + i % 7 * 85, delay: 290 + i % 8 * 32, fill: "backwards"});
      track(a, () => item.node.remove());
    }
  }

  function syncMotion() {
    replay.hidden = reduced.matches;
    if (reduced.matches) clear();
  }
  replay.addEventListener("click", celebrate);
  reduced.addEventListener?.("change", syncMotion);
  document.addEventListener("visibilitychange", () => { if (document.hidden) clear(); });
  syncMotion();
  celebrate();
})();
