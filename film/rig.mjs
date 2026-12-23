/** Films the real app frame by frame, on a clock that only moves when a frame is taken. */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const FPS = Number(process.env.FPS ?? 60);
const REAL = path.join(HERE, "../data/raw/receipts");
const OUT = process.env.FILM_OUT ?? path.join(HERE, "out");
const { chromium } = await import(process.env.PLAYWRIGHT ? pathToFileURL(process.env.PLAYWRIGHT).href : "playwright-core");
const times = JSON.parse(fs.readFileSync(path.join(HERE, "audio/times.json"), "utf8"));

function clock() {
  let now = 0, film = 0, id = 1;
  const raf = new Map(), timers = new Map(), seen = new Map(), layers = new Set();
  const base = Date.now();
  performance.now = () => now;
  Date.now = () => base + now;
  Object.defineProperty(window, "devicePixelRatio", { get: () => (innerWidth < 600 ? 1.6 : 1.5) });
  Object.defineProperty(Navigator.prototype, "userActivation", { get: () => ({ hasBeenActive: true, isActive: true }) });
  window.requestAnimationFrame = (f) => (raf.set(id, f), id++);
  window.cancelAnimationFrame = (i) => raf.delete(i);
  window.setTimeout = (f, ms = 0, ...a) => (timers.set(id, { at: now + ms, f: () => f(...a) }), id++);
  window.clearTimeout = (i) => timers.delete(i);
  window.__film = () => film;
  window.__layer = (f) => (layers.add(f), () => layers.delete(f));
  // The app's own sounds, collected on the film's timeline instead of being played.
  window.AudioContext = function () {
    const tape = (window.__tape = new OfflineAudioContext(2, 48000 * 90, 48000));
    Object.defineProperty(tape, "currentTime", { get: () => film / 1000 });
    Object.defineProperty(tape, "state", { get: () => "running" });
    tape.resume = tape.suspend = async () => {};
    return tape;
  };
  window.__sound = async () => {
    if (!window.__tape) return null;
    const { createBuffer } = window;
    const b = await window.__tape.startRendering(), l = b.getChannelData(0), r = b.getChannelData(1), n = Math.min(l.length, Math.ceil((film / 1000 + 1.5) * 48000));
    const pcm = new Int16Array(n * 2);
    for (let i = 0; i < n; i++) { pcm[i * 2] = Math.max(-1, Math.min(1, l[i])) * 32767; pcm[i * 2 + 1] = Math.max(-1, Math.min(1, r[i])) * 32767; }
    const bytes = new Uint8Array(pcm.buffer); let s = "";
    for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768));
    return btoa(s);
  };
  window.__step = async (ms, filmMs) => {
    now += ms; film += filmMs;
    for (const [i, t] of [...timers]) if (t.at <= now) { timers.delete(i); t.f(); }
    for (const a of document.getAnimations()) {
      if (!seen.has(a)) { if (a.playState === "paused") continue; seen.set(a, now); a.pause(); }
      const end = a.effect?.getComputedTiming().endTime ?? 0, t = now - seen.get(a);
      if (t >= end) { try { a.finish(); } catch { a.cancel(); } } else a.currentTime = t;
    }
    const run = [...raf.values()]; raf.clear();
    for (const f of run) f(now);
    for (const f of layers) f(film);
    await new Promise((r) => { const c = new MessageChannel(); c.port1.onmessage = r; c.port2.postMessage(0); });
  };
}

export async function film(name, direct, { url = "http://127.0.0.1:8765/", intro = false } = {}) {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ executablePath: process.env.CHROME ?? "C:/Program Files/Google/Chrome/Application/chrome.exe", headless: true, args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--hide-scrollbars", "--force-color-profile=srgb", "--disable-web-security"] });
  const context = await browser.newContext({ viewport: { width: 1440, height: 810 }, bypassCSP: true, acceptDownloads: true, locale: "en-GB" });
  await context.addInitScript(clock);
  if (!intro) await context.addInitScript(() => { try { sessionStorage.setItem("intro", "1"); } catch {} });
  const page = await context.newPage();
  page.on("pageerror", (e) => console.log(name, "PAGE ERROR", e.message));
  await page.route("**/v1/receipts*", async (route) => {
    const file = /filename="([\w-]+)\./.exec(route.request().postDataBuffer().toString("latin1"))[1];
    if (file === "notes") return route.fulfill({ status: 422, contentType: "application/json", body: '{"detail":"not a picture"}' });
    await route.fulfill({ status: 200, contentType: "application/json", body: fs.readFileSync(path.join(HERE, `answers/${file}.json`), "utf8") });
  });
  // The phone shot shows the app inside a frame, which the app rightly forbids on the open web.
  await page.route("**/?phone", async (route) => {
    const response = await route.fetch(); const headers = { ...response.headers() };
    delete headers["x-frame-options"]; delete headers["content-security-policy"];
    await route.fulfill({ response, headers });
  });
  await page.route("**/real/*", (route) => route.fulfill({ path: path.join(REAL, path.basename(new URL(route.request().url()).pathname)) }));
  await page.goto(url);
  await page.addStyleTag({ path: path.join(HERE, "film.css") });
  await page.addScriptTag({ path: path.join(HERE, "layer.js") });
  const cdp = await context.newCDPSession(page);
  const video = path.join(OUT, `${name}.mp4`);
  let encoder, frames = 0, rate = 1, rolling = false, busyUntil = 0;
  const voice = [], marks = {};
  const frameMs = 1000 / FPS;

  const f = {
    page, context,
    get t() { return (frames / FPS) * 1000; },
    /** Start recording. Everything before this is off camera. */
    roll() {
      encoder = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-c:v", "mjpeg", "-r", String(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", video], { stdio: ["pipe", "inherit", "inherit"] });
      rolling = true;
    },
    async frame() {
      await page.evaluate(([a, b]) => window.__step(a, b), [frameMs * rate, rolling ? frameMs : 0]);
      for (const child of page.frames()) if (child !== page.mainFrame()) await child.evaluate(([a, b]) => window.__step?.(a, b), [frameMs * rate, 0]).catch(() => {});
      if (!rolling) return;
      const { data } = await cdp.send("Page.captureScreenshot", { format: "jpeg", quality: 95, optimizeForSpeed: true, clip: { x: 0, y: 0, width: 1440, height: 810, scale: 4 / 3 } });
      if (!encoder.stdin.write(Buffer.from(data, "base64"))) await new Promise((r) => encoder.stdin.once("drain", r));
      frames++;
    },
    /** Let film time pass. */
    async wait(ms) { const n = Math.round(ms / frameMs); for (let i = 0; i < n; i++) await f.frame(); },
    async until(test, arg, limit = 30000) {
      for (let spent = 0; spent < limit; spent += frameMs) { if (await page.evaluate(test, arg)) return; await f.frame(); }
      throw new Error(`${name}: waited too long for ${test}`);
    },
    /** Jump ahead off camera. */
    async skip(ms) { for (let t = 0; t < ms; t += 40) await page.evaluate(() => window.__step(40, 0)); },
    async skipUntil(test, arg) { for (let i = 0; i < 2500; i++) { if (await page.evaluate(test, arg)) return; await page.evaluate(() => window.__step(40, 0)); if (i % 20 === 0) await page.waitForTimeout(10); } throw new Error(`${name}: skipped too long for ${test}`); },
    /** Slow the app down or speed it up. The film, voice and graphics keep their own time. */
    rate(value) { rate = value; },
    say(line, delay = 0) { const at = f.t + delay; voice.push({ line, at }); busyUntil = at + times[line] * 1000; },
    async spoken(pause = 250) { await f.wait(Math.max(0, busyUntil - f.t) + pause); },
    mark(key) { marks[key] = f.t; },
    do: (fn, ...args) => page.evaluate(([fn, args]) => window.L[fn](...args), [fn, args]),
    async cursor(selector, ms = 700, dx = 0.5, dy = 0.5) {
      const box = await page.evaluate((s) => { const r = document.querySelector(s).getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map((v) => v / 0.75); }, selector);
      await f.do("move", box[0] + box[2] * dx, box[1] + box[3] * dy, ms); await f.wait(ms);
    },
    async click(selector, ms = 700) { await f.cursor(selector, ms); await f.do("press"); await f.wait(110); await page.evaluate((s) => { const e = document.querySelector(s); if (e.matches("input")) e.focus({ preventScroll: true }); e.click(); }, selector); },
    async sample(i) { await page.evaluate((k) => document.querySelectorAll("#samples button")[k].click(), i); await page.waitForTimeout(350); },
    /** The app's own file input, given real files. */
    async upload(names) { await page.setInputFiles("#file", names.map((n) => path.join(REAL, n))); await page.waitForTimeout(400); },
    slip: () => f.until(() => !document.getElementById("slip").hidden),
    status: (text) => f.until((s) => document.getElementById("status").textContent.startsWith(s), text),
  };
  // Fonts, textures and shaders first.
  for (let i = 0; i < 400; i++) { await page.waitForTimeout(8); if (await page.evaluate(() => document.body.classList.contains("ready"))) break; await page.evaluate(() => window.__step(1, 0)); }
  const began = Date.now();
  await direct(f);
  encoder.stdin.end(); await new Promise((r) => encoder.once("close", r));
  const sound = await page.evaluate(() => window.__sound());
  if (sound) fs.writeFileSync(path.join(OUT, `${name}.pcm`), Buffer.from(sound, "base64"));
  fs.writeFileSync(path.join(OUT, `${name}.json`), JSON.stringify({ name, seconds: frames / FPS, voice, marks }, null, 1));
  console.log(`${name}: ${(frames / FPS).toFixed(1)} s, ${frames} frames, ${((Date.now() - began) / frames).toFixed(0)} ms each`);
  await browser.close();
}
