/** Motion graphics drawn over the app. They run on film time, so slowing the app does not slow them. */
window.L = (() => {
  const root = document.createElement("div"); root.id = "film"; document.documentElement.append(root);
  const ease = { out: (t) => 1 - (1 - t) ** 4, inOut: (t) => (t < 0.5 ? 8 * t ** 4 : 1 - (-2 * t + 2) ** 4 / 2), in: (t) => t ** 3, back: (t) => 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2, line: (t) => t };
  const run = (ms, step, curve = "inOut", delay = 0) => new Promise((done) => { const from = window.__film() + delay; const stop = window.__layer((now) => { const t = Math.min(Math.max((now - from) / ms, 0), 1); if (now >= from) step(ease[curve](t)); if (t === 1) { stop(); done(); } }); });
  const add = (cls, html = "", style = {}) => { const e = document.createElement("div"); e.className = cls; e.innerHTML = html; Object.assign(e.style, style); root.append(e); return e; };
  const cursor = add("cursor", '<svg viewBox="0 0 24 24"><path d="M4 2l15.500 9.200-6.900 1.500-3.700 6.300z" fill="#fff" stroke="#12143a" stroke-width="1.700" stroke-linejoin="round"/></svg>', { transform: "translate(2100px,1200px)" });
  let at = [2100, 1200]; const cam = { s: 1, x: 960, y: 540, r: 0 }; const named = {};
  const teeth = (side, p) => { const n = 22, a = []; for (let i = 0; i <= n; i++) a.push(`${side === "r" ? p + (i % 2 ? 0 : 2.2) : p - (i % 2 ? 0 : 2.2)}% ${(i / n) * 100}%`); return a; };
  function tell(x, y) { window.dispatchEvent(new PointerEvent("pointermove", { clientX: x * 0.75, clientY: y * 0.75, bubbles: true })); }
  return {
    move(x, y, ms = 700, curve = "inOut") { const [a, b] = at; at = [x, y]; const lift = Math.min(90, Math.hypot(x - a, y - b) * 0.12); run(ms, (t) => { const px = a + (x - a) * t, py = b + (y - b) * t - Math.sin(t * Math.PI) * lift; cursor.style.transform = `translate(${px}px,${py}px)`; tell(px, py); }, curve); },
    press() { const [x, y] = at; run(230, (t) => (cursor.firstChild.style.transform = `scale(${1 - Math.sin(t * Math.PI) * 0.28})`), "line"); const r = add("ripple", "", { left: x + "px", top: y + "px" }); run(520, (t) => { r.style.transform = `scale(${0.3 + t * 1.3})`; r.style.opacity = 1 - t; }, "out").then(() => r.remove()); },
    /** Files held under the cursor, fanned out like cards. */
    hand(names) {
      const held = (named.hand = names.map((n) => add("held", n.startsWith("/") ? `<img src="${n}">` : `<b>${n}</b>`))); root.append(cursor);
      named.stop = window.__layer(() => { const [, x, y] = /translate\(([-\d.]+)px, ?([-\d.]+)px/.exec(cursor.style.transform) ?? [0, 2300, 500]; held.forEach((e, i) => (e.style.transform = `translate(${x - 150 + (i - 1) * 96}px,${y - 60 + Math.abs(i - 1) * 26}px) rotate(${(i - 1) * 13}deg)`)); });
    },
    letGo() { named.stop(); named.hand.forEach((e, i) => { const from = e.style.transform; run(420, (t) => { e.style.transform = `${from} translateY(${t * 120}px) scale(${1 - t})`; }, "in", i * 60).then(() => e.remove()); }); },
    /** A drawn file window. The real one belongs to the computer and would show its folders. */
    picker(names) {
      const e = (named.picker = add("picker", `<header>receipts</header><div>${names.map((n) => `<figure><img src="/real/${n}"><figcaption>${n}</figcaption></figure>`).join("")}</div><button>Open</button>`)); root.append(cursor);
      run(520, (t) => { e.style.transform = `translateY(${(1 - t) * 500}px) scale(${0.8 + t * 0.2}) rotate(${(1 - t) * -5}deg)`; e.style.opacity = Math.min(1, t * 2); }, "back");
    },
    pick(i, n) { const e = named.picker.querySelectorAll("figure")[i]; e.dataset.n = n; e.classList.add("on"); run(300, (t) => (e.style.transform = `scale(${1 + Math.sin(t * Math.PI) * 0.09}) rotate(${-2 * t}deg)`), "line"); },
    closePicker() { const e = named.picker; run(360, (t) => { e.style.transform = `translateY(${-t * 160}px) scale(${1 - t * 0.7})`; e.style.opacity = 1 - t; }, "in").then(() => e.remove()); },
    hideCursor(yes = true) { cursor.style.opacity = yes ? 0 : 1; },
    /** Push the camera in on a point of the screen. */
    cam(s, x = 960, y = 540, ms = 900, r = 0, curve = "inOut") { const c = { ...cam }; if (s >= 1) { const w = 960 / s, h = 540 / s; x = Math.min(1920 - w, Math.max(w, x)); y = Math.min(1080 - h, Math.max(h, y)); } Object.assign(cam, { s, x, y, r }); const put = (t) => { const k = c.s + (s - c.s) * t, X = c.x + (x - c.x) * t, Y = c.y + (y - c.y) * t, R = c.r + (r - c.r) * t; document.body.style.transformOrigin = "0 0"; document.body.style.transform = k === 1 && !R && t === 1 && X === 960 && Y === 540 ? "" : `translate(720px,405px) rotate(${R}deg) scale(${k * (1 + Math.abs(R) * 0.034)}) translate(${-X * 0.75}px,${-Y * 0.75}px)`; }; if (ms) run(ms, put, curve); else put(1); },
    /** A torn sheet sweeps across. `cover` stays until `reveal`. */
    cover(word = "", color = "#f3ff3d", ink = "#12143a", ms = 420, instant = false) { const w = (named.wipe = add("wipe", `<b>${word}</b>`, { background: color, color: ink })); const b = w.firstChild; b.style.fontSize = Math.min(336, 336 * (1640 / Math.max(1, b.offsetWidth))) + "px"; const put = (t) => { const p = -4 + t * 108; w.style.clipPath = `polygon(0% 0%, ${teeth("r", p).join(",")}, 0% 100%)`; b.style.transform = `translateX(${(1 - t) * -420}px) skewX(${(1 - t) * 18}deg) scale(${1 + (1 - t) * 0.12})`; }; if (instant) put(1); else run(ms, put, "inOut"); },
    reveal(ms = 460) { const w = named.wipe; if (!w) return; const b = w.firstChild; run(ms, (t) => { const p = -4 + t * 108; w.style.clipPath = `polygon(${teeth("r", p).join(",")}, 104% 100%, 104% 0%)`; b.style.transform = `translateX(${t * 420}px) skewX(${t * -18}deg)`; }, "inOut").then(() => w.remove()); },
    /** Words that spring open one by one. */
    cap(id, text, style, gap = 70, cls = "") { const e = (named[id] = add("cap " + cls, "", style)); text.split(" ").forEach((word, i) => { const s = document.createElement("span"); s.className = "w"; s.textContent = word + " "; e.append(s); s.style.opacity = 0; run(620, (t) => { s.style.opacity = Math.min(1, t * 3); s.style.transform = `translateY(${(1 - t) * 90}px) rotate(${(1 - t) * (i % 2 ? 16 : -16)}deg) scale(${0.5 + t * 0.5}) skewX(${(1 - t) * -20}deg)`; }, "back", i * gap); }); },
    uncap(id, ms = 320) { const e = named[id]; if (!e) return; [...e.children].forEach((s, i) => run(ms, (t) => { s.style.transform = `translateY(${-t * 70}px) rotate(${t * (i % 2 ? -14 : 14)}deg) scale(${1 - t * 0.6})`; s.style.opacity = 1 - t; }, "in", i * 22)); run(ms + e.children.length * 22 + 60, () => {}, "line").then(() => e.remove()); },
    type(id, text, style, per = 55, cls = "cap") { const e = (named[id] = add(cls, "", style)); const steps = []; let s = ""; for (const c of text) { if (c === "~") s = s.slice(0, -1); else s += c; steps.push(s); } run(steps.length * per, (t) => { e.textContent = steps[Math.min(steps.length - 1, Math.floor(t * steps.length))] + "|"; }, "line"); },
    card(id, html, style, from = [0, 700, 10]) { const e = (named[id] = add("slipcard", html, style)); run(820, (t) => (e.style.transform = `translate(${from[0] * (1 - t)}px,${from[1] * (1 - t)}px) rotate(${from[2] * (1 - t) + (style.tilt ?? 0)}deg)`), "back"); },
    lines(id, rows, gap = 130) { const e = named[id].querySelector(".term"); rows.forEach((r, i) => run(1, () => { const d = document.createElement("div"); d.innerHTML = r || "&nbsp;"; e.append(d); }, "line", i * gap)); },
    leave(id, to = [0, 900, -14], ms = 600) { const e = named[id]; run(ms, (t) => (e.style.transform = `translate(${to[0] * t}px,${to[1] * t}px) rotate(${to[2] * t}deg)`), "in").then(() => e.remove()); },
    phone(url, style) { const e = (named.phone = add("phone", `<iframe src="${url}"></iframe>`, style)); e.style.transform = "translateY(1300px)"; },
    phoneIn() { const e = named.phone; run(1000, (t) => (e.style.transform = `perspective(1800px) translateY(${(1 - t) * 1200}px) rotateY(${(1 - t) * 50 - 9}deg) rotateZ(${(1 - t) * 12 - 3}deg)`), "back"); },
    score(style) { const g = (named.grid = add("grid", "", style)); for (let i = 0; i < 30; i++) { const d = document.createElement("div"); g.append(d); d.style.transform = "scale(0)"; run(420, (t) => (d.style.transform = `scale(${t}) rotate(${(1 - t) * 40}deg)`), "back", i * 26); } },
    mark(i, ok) { const d = named.grid.children[i]; run(260, (t) => { d.textContent = ok ? "\u2713" : "\u2717"; d.style.color = ok ? "#0b7d4c" : "#fff"; d.style.background = ok ? "#f3ff3d" : "#e23314"; d.style.transform = `scale(${1 + Math.sin(t * Math.PI) * 0.22})`; }, "line"); },
    count(id, style, to, ms) { const e = (named[id] = add("cap", "0", style)); run(ms, (t) => (e.textContent = Math.round(to * t)), "line"); },
    note(id, text, style) { const e = (named[id] = add("note", "", style)); e.textContent = text; run(500, (t) => (e.style.opacity = t), "out"); },
    flash(color = "#fff", ms = 260) { const e = add("wipe", "", { background: color }); run(ms, (t) => (e.style.opacity = 1 - t), "out").then(() => e.remove()); },
    hide(selector, yes = true) { document.querySelectorAll(selector).forEach((e) => e.classList.toggle("stagehand", yes)); },
    bare() { document.body.classList.add("bare"); },
    clear() { root.querySelectorAll(":scope > :not(.cursor)").forEach((e) => e.remove()); },
  };
})();
