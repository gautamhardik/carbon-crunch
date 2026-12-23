/** Small animation helpers driven by the render loop, so everything shares one clock. */

type Task = (now: number) => boolean;
const tasks = new Set<Task>();

export const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

export const ease = {
  out: (t: number) => 1 - (1 - t) ** 3,
  inOut: (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2),
  in: (t: number) => t ** 3,
  back: (t: number) => 1 + 2.2 * (t - 1) ** 3 + 1.2 * (t - 1) ** 2,
  linear: (t: number) => t,
};

export function runTasks(now: number): void {
  for (const task of tasks) if (task(now)) tasks.delete(task);
}

/** Calls `step` with 0..1 over `ms`. Resolves when done. With reduced motion it jumps to the end. */
export function animate(ms: number, step: (t: number) => void, curve = ease.inOut): Promise<void> {
  if (calm) {
    step(1);
    return Promise.resolve();
  }
  return new Promise((resolve) => {
    let start = -1;
    tasks.add((now) => {
      if (start < 0) start = now;
      const t = Math.min((now - start) / ms, 1);
      step(curve(t));
      if (t === 1) resolve();
      return t === 1;
    });
  });
}

export const wait = (ms: number) => animate(ms, () => {}, ease.linear);
export const mix = (a: number, b: number, t: number) => a + (b - a) * t;
export const clamp = (v: number, low = 0, high = 1) => Math.min(high, Math.max(low, v));

/** Deterministic random numbers, so a given receipt always crumples the same way. */
export function seeded(seed: number): () => number {
  let s = seed >>> 0 || 1;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
