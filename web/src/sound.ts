/** All sounds are synthesised here; there are no audio files. */

let context: AudioContext | undefined;
let master: GainNode;
let noise: AudioBuffer;
let on = true;

function ready(): AudioContext | undefined {
  if (!on || !navigator.userActivation?.hasBeenActive) return undefined;
  if (!context) {
    context = new AudioContext();
    master = context.createGain();
    master.gain.value = 0.5;
    master.connect(context.destination);
    noise = context.createBuffer(1, context.sampleRate * 2, context.sampleRate);
    const data = noise.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
  }
  if (context.state === "suspended") void context.resume();
  return context;
}

function burst(at: number, length: number, type: BiquadFilterType, from: number, to: number, level: number, q = 1): void {
  const ctx = context!;
  const source = ctx.createBufferSource();
  source.buffer = noise;
  source.loop = true;
  const filter = ctx.createBiquadFilter();
  filter.type = type;
  filter.Q.value = q;
  filter.frequency.setValueAtTime(from, at);
  filter.frequency.exponentialRampToValueAtTime(to, at + length);
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(0.0001, at);
  gain.gain.exponentialRampToValueAtTime(level, at + Math.min(0.012, length / 4));
  gain.gain.exponentialRampToValueAtTime(0.0001, at + length);
  source.connect(filter).connect(gain).connect(master);
  source.start(at, Math.random());
  source.stop(at + length + 0.02);
}

function tone(at: number, length: number, from: number, to: number, level: number, type: OscillatorType = "sine"): void {
  const ctx = context!;
  const osc = ctx.createOscillator();
  osc.type = type;
  osc.frequency.setValueAtTime(from, at);
  osc.frequency.exponentialRampToValueAtTime(to, at + length);
  const gain = ctx.createGain();
  gain.gain.setValueAtTime(level, at);
  gain.gain.exponentialRampToValueAtTime(0.0001, at + length);
  osc.connect(gain).connect(master);
  osc.start(at);
  osc.stop(at + length + 0.02);
}

const recipes = {
  crunch(t: number) {
    for (let i = 0; i < 22; i++) burst(t + Math.random() * 0.55, 0.02 + Math.random() * 0.05, "bandpass", 2200 + Math.random() * 4200, 1500, 0.35 * Math.random(), 1.4);
  },
  uncrunch(t: number) {
    for (let i = 0; i < 30; i++) burst(t + (i / 30) * 1.1 + Math.random() * 0.04, 0.03, "bandpass", 1600 + i * 130, 2600, 0.22 * Math.random(), 1.2);
  },
  scan(t: number) {
    tone(t, 1.1, 180, 420, 0.05, "triangle");
    burst(t, 1.1, "bandpass", 700, 2600, 0.05, 6);
  },
  mark(t: number) {
    burst(t, 0.28, "bandpass", 1500, 3400, 0.16, 4);
  },
  pin(t: number) {
    tone(t, 0.07, 1500, 700, 0.12, "triangle");
    burst(t, 0.03, "highpass", 3000, 5000, 0.1);
  },
  stamp(t: number) {
    tone(t, 0.32, 150, 42, 0.9);
    burst(t, 0.12, "lowpass", 1800, 200, 0.8);
  },
  spike(t: number) {
    burst(t, 0.09, "highpass", 2500, 6000, 0.3);
    tone(t + 0.05, 0.5, 2100, 2050, 0.05);
  },
  key(t: number) {
    tone(t, 0.05, 420, 210, 0.2, "square");
    burst(t, 0.03, "highpass", 2000, 4000, 0.15);
  },
  print(t: number) {
    for (let i = 0; i < 26; i++) burst(t + i * 0.062, 0.04, "bandpass", 1900 + (i % 3) * 320, 1500, 0.2, 3);
  },
  bell(t: number) {
    tone(t, 1.4, 1320, 1318, 0.16);
    tone(t, 0.9, 2640, 2636, 0.08);
  },
  whoosh(t: number) {
    burst(t, 0.5, "bandpass", 300, 1500, 0.18, 0.8);
  },
};

export function play(name: keyof typeof recipes): void {
  const ctx = ready();
  if (ctx) recipes[name](ctx.currentTime + 0.01);
}

export function toggleSound(): boolean {
  on = !on;
  if (!on) void context?.suspend();
  return on;
}
