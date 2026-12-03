// Look-only helpers: a live clock, the alarm state on <body>, the event counter and the 24-hour ring.
// main.js does all the real work; this file only reads what it shows.
(() => {
  const $ = (id) => document.getElementById(id);
  const pad = (n) => String(n).padStart(2, "0");
  function tick() {
    const d = new Date();
    for (const el of document.querySelectorAll("[data-clock]")) el.textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
    for (const el of document.querySelectorAll("[data-date]")) el.textContent = d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
    drawRing();
  }
  // banner class (idle / ok / warn / bad) -> body[data-state], so the whole page can react to an alarm
  const banner = $("banner");
  const sync = () => {
    const s = ["bad", "warn", "ok"].find((c) => banner.classList.contains(c)) || "idle";
    document.body.dataset.state = s;
    for (const el of document.querySelectorAll("[data-led]")) el.classList.toggle("on", el.dataset.led.split(" ").includes(s));
  };
  new MutationObserver(sync).observe(banner, { attributes: true, attributeFilter: ["class"] });
  sync();
  const log = $("log");
  const count = () => { for (const el of document.querySelectorAll("[data-count]")) el.textContent = log.children.length; };
  new MutationObserver(count).observe(log, { childList: true });
  count();

  // 24-hour ring: open hours vs closed (armed) hours, with a hand for the time now
  const ring = $("ring");
  function arc(cx, cy, r, a0, a1) {
    const p = (a) => [cx + r * Math.sin(a), cy - r * Math.cos(a)];
    const [x0, y0] = p(a0), [x1, y1] = p(a1), big = ((a1 - a0 + 2 * Math.PI) % (2 * Math.PI)) > Math.PI ? 1 : 0;
    return `M${x0.toFixed(1)} ${y0.toFixed(1)} A${r} ${r} 0 ${big} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  const mins = (v, dflt) => { const [h, m] = (v || dflt).split(":").map(Number); return h * 60 + m; };
  function drawRing() {
    if (!ring) return;
    const mode = $("armed").value, a = (m) => (m / 1440) * 2 * Math.PI;
    const o = mins($("openFrom").value, "08:00"), c = mins($("openUntil").value, "18:00");
    const d = new Date(), now = d.getHours() * 60 + d.getMinutes();
    let segs = "";
    if (mode === "hours") {
      segs = `<path d="${arc(100, 100, 78, a(c), a(o) + (o <= c ? 2 * Math.PI : 0))}" class="r-closed"/>` +
             `<path d="${arc(100, 100, 78, a(o), a(c) + (c < o ? 2 * Math.PI : 0))}" class="r-open"/>`;
    } else {
      segs = `<circle cx="100" cy="100" r="78" class="${mode === "always" ? "r-closed" : "r-off"}"/>`;
    }
    let ticks = "";
    for (let h = 0; h < 24; h++) {
      const ang = a(h * 60), r0 = h % 6 ? 92 : 89;
      ticks += `<line x1="${(100 + r0 * Math.sin(ang)).toFixed(1)}" y1="${(100 - r0 * Math.cos(ang)).toFixed(1)}" x2="${(100 + 96 * Math.sin(ang)).toFixed(1)}" y2="${(100 - 96 * Math.cos(ang)).toFixed(1)}" class="r-tick"/>`;
    }
    const lbl = [0, 6, 12, 18].map((h) => { const ang = a(h * 60); return `<text x="${(100 + 58 * Math.sin(ang)).toFixed(1)}" y="${(104 - 58 * Math.cos(ang)).toFixed(1)}" class="r-lbl">${pad(h)}</text>`; }).join("");
    const na = a(now);
    const armedNow = mode === "always" || (mode === "hours" && !(o <= c ? now >= o && now < c : now >= o || now < c));
    ring.innerHTML = `<svg viewBox="0 0 200 200" aria-hidden="true">${segs}${ticks}${lbl}
      <line x1="100" y1="100" x2="${(100 + 84 * Math.sin(na)).toFixed(1)}" y2="${(100 - 84 * Math.cos(na)).toFixed(1)}" class="r-hand"/>
      <circle cx="100" cy="100" r="5" class="r-hub"/></svg>`;
    const st = $("ringState");
    if (st) { st.textContent = armedNow ? "Armed now" : mode === "off" ? "Person alarm off" : "Shop open, not armed"; st.className = "ring-state " + (armedNow ? "armed" : "open"); }
  }
  for (const id of ["armed", "openFrom", "openUntil"]) $(id).addEventListener("input", drawRing);
  tick();
  setInterval(tick, 1000);
})();
