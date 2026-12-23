"""Score, mix and assemble the film. Usage: mix.py SCENE_FOLDER OUTPUT.mp4

The music is composed here, note by note, to the length of the cut. Nothing is sampled or licensed.
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, resample_poly, sosfilt

SR = 48000
here, folder, output = Path(__file__).parent, Path(sys.argv[1]), Path(sys.argv[2])
scenes = [json.loads(p.read_text()) for p in sorted(folder.glob("s*.json"))]
total = sum(s["seconds"] for s in scenes)
n = int(total * SR) + SR
starts = np.cumsum([0] + [s["seconds"] for s in scenes[:-1]])
where = {s["name"].split("_")[0]: float(t) for s, t in zip(scenes, starts, strict=True)}
marks = {s["name"].split("_")[0]: {k: v / 1000 for k, v in s["marks"].items()} for s in scenes}
rng = np.random.default_rng(7)


def stereo():
    return np.zeros((n, 2))


def put(bus, at, sound, pan=0.0, gain=1.0):
    i = int(at * SR)
    if i >= n or i < 0:
        return
    s = sound[: n - i]
    left, right = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    bus[i : i + len(s), 0] += s * left * gain
    bus[i : i + len(s), 1] += s * right * gain


def tone(seconds):
    return np.arange(int(seconds * SR)) / SR


def filt(x, kind, freq):
    return sosfilt(butter(2, np.array(freq) / (SR / 2), kind, output="sos"), x, axis=0)


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def pluck(note, seconds=1.1, bright=1.0):  # a soft marimba
    t = tone(seconds)
    f = hz(note)
    return (
        np.sin(2 * np.pi * f * t) * np.exp(-t * 5.5)
        + 0.38 * bright * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 15)
        + 0.14 * bright * np.sin(2 * np.pi * f * 9.5 * t) * np.exp(-t * 42)
    ) * np.minimum(t * 900, 1)


def bass(note, seconds):
    t = tone(seconds)
    f = hz(note)
    env = np.minimum(t * 120, 1) * np.exp(-t * 2.1) * np.minimum((seconds - t) * 60, 1)
    return np.tanh(1.5 * np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * env


def pad(notes, seconds):
    t = tone(seconds)
    out = np.zeros(len(t))
    for m in notes:
        for d in (-0.07, 0.0, 0.06):
            f = hz(m + d)
            out += np.sin(2 * np.pi * f * t + rng.random() * 6) + 0.3 * np.sin(4 * np.pi * f * t)
    return (
        filt(out, "lowpass", 1500)
        * np.minimum(t / 0.7, 1)
        * np.minimum((seconds - t) / 0.7, 1)
        / (len(notes) * 3)
    )


def kick():
    t = tone(0.32)
    return np.sin(2 * np.pi * (46 * t + 9 * (1 - np.exp(-t * 34)))) * np.exp(-t * 11)


def paper(length=0.05, low=2600, high=7000):  # percussion made of paper rustle
    t = tone(length)
    return filt(rng.normal(size=len(t)), "bandpass", [low, high]) * np.exp(-t * (3.2 / length))


def clap():
    x = np.zeros(int(0.22 * SR))
    for d in (0, 0.011, 0.023):
        i = int(d * SR)
        p = paper(0.13, 900, 5200)
        x[i : i + len(p)] += p[: len(x) - i]
    return x


def riser(seconds):
    t = tone(seconds)
    x = rng.normal(size=len(t))
    out = np.zeros(len(t))
    step = 2048
    for i in range(0, len(t), step):
        k = i / len(t)
        seg = x[max(0, i - 400) : i + step]
        out[i : i + step] = filt(seg, "bandpass", [300 + 2600 * k, 900 + 7600 * k])[-len(out[i : i + step]) :]
    return out * (t / seconds) ** 2.4


def boom():
    t = tone(1.5)
    return np.sin(2 * np.pi * (38 * t + 14 * (1 - np.exp(-t * 9)))) * np.exp(-t * 3.1) + 0.25 * filt(
        rng.normal(size=len(t)), "lowpass", 480
    ) * np.exp(-t * 7)


def chime(note):
    t = tone(2.4)
    return sum(np.sin(2 * np.pi * hz(note) * k * t) * np.exp(-t * (1.7 + k)) / k for k in (1, 2.01, 3.02))


# --- music: 112 beats a minute, one chord a bar, thinner under the story and fuller when things work
beat = 60 / 112
bar = 4 * beat
music, drums = stereo(), stereo()
chords = [(53, [65, 69, 72, 76]), (50, [65, 69, 72, 77]), (46, [65, 70, 74, 77]), (48, [64, 67, 72, 74])]


def level(t):
    for scene, value in (
        ("s11", 1),
        ("s10", 2),
        ("s09", 3),
        ("s08", 3),
        ("s07", 3),
        ("s06", 1),
        ("s05", 3),
        ("s04", 3),
        ("s03r", 3),
        ("s03", 2),
        ("s02", 2),
    ):
        if t >= where[scene]:
            if scene == "s03" and "stamp" in marks["s03"] and t >= where["s03"] + marks["s03"]["stamp"]:
                return 3
            if scene == "s03" and t >= where["s03"] + marks["s03"].get("total", 1e9):
                return 1
            if scene == "s06" and t >= where["s06"] + marks["s06"].get("stamp3", 1e9):
                return 3
            return value
    return 0


first = where["s02"] + marks["s02"]["name"]  # the beat lands when the name opens
grid = first - np.ceil(first / bar) * bar
pattern = [0, 2, 1, 3, 2, 1, 3, 2]
b = 0
while grid + b * bar < total:
    t0 = grid + b * bar
    root, notes = chords[b % 4]
    lv = level(max(t0, 0) + 0.05)
    if t0 >= 0:
        put(music, t0, pad([m - 12 for m in notes[:3]] + [notes[1]], bar + 0.7), 0, 0.17 if lv else 0.11)
        for e in range(8):
            t = t0 + e * beat / 2 + (0.018 if e % 2 else 0)
            if lv >= 1 and (lv > 1 or e % 2 == 0):
                put(
                    music,
                    t,
                    pluck(notes[pattern[(e + b) % 8]] + (12 if lv == 3 and e in (3, 6) else 0)),
                    -0.45 + 0.13 * e,
                    0.14 + 0.03 * (e == 0),
                )
            if lv >= 2:
                put(drums, t, paper(0.045 if e % 2 else 0.028), 0.35, 0.10 if e % 2 else 0.06)
        for k in range(4):
            if lv >= 2 and k in (0, 2):
                put(drums, t0 + k * beat, kick(), 0, 0.42)
            if lv >= 3 and k in (1, 3):
                put(drums, t0 + k * beat, clap(), -0.1, 0.19)
        if lv >= 1:
            put(music, t0, bass(root - 12, beat * 1.6), 0, 0.23)
            if lv >= 2:
                put(music, t0 + beat * 2.5, bass(root - 12 + (7 if b % 2 else 0), beat * 1.2), 0, 0.19)
    b += 1


def echo(x, seconds, amount):
    d = int(seconds * SR)
    out = x.copy()
    for k in range(1, 5):
        out[d * k :] += np.roll(x, k % 2, axis=1)[: -d * k] * amount**k
    return out


music = echo(music, beat * 0.75, 0.27)

# --- accents on the cuts and key moments
accents = stereo()
for t in starts[1:]:
    r = riser(0.75)
    put(accents, t - 0.75, r, 0, 0.16)
    put(accents, t, paper(0.4, 500, 5000), 0, 0.24)
put(accents, first, boom(), 0, 0.42)
put(accents, first, chime(84), 0.2, 0.05)
for scene in ("s03", "s04", "s05"):
    put(accents, where[scene] + marks[scene]["stamp"], chime(89), 0.2, 0.045)
for i in range(30):
    put(
        accents,
        where["s10"] + marks["s10"]["ticks"] + i * 0.05,
        pluck(72 + [0, 2, 4, 7, 9][i % 5] + 12 * (i // 15), 0.4),
        -0.6 + i / 25,
        0.06,
    )
put(accents, where["s10"] + marks["s10"]["score"], boom(), 0, 0.36)
end = where["s11"] + marks["s11"]["name"]
put(accents, end, boom(), 0, 0.42)
for i, m in enumerate((77, 81, 84, 89)):
    put(accents, where["s11"] + marks["s11"]["tag"] + 0.9 + i * 0.09, chime(m), -0.3 + 0.2 * i, 0.06)

# --- the app's own sounds, and the voice
effects, voice = stereo(), stereo()
for s, t in zip(scenes, starts, strict=True):
    pcm = folder / f"{s['name']}.pcm"
    if pcm.exists():
        x = np.frombuffer(pcm.read_bytes(), "<i2").reshape(-1, 2) / 32768
        x = x[: int(s["seconds"] * SR)]
        i = int(t * SR)
        effects[i : i + len(x)] += x[: n - i]
    for v in s["voice"]:
        x, sr = sf.read(here / "audio" / f"{v['line']}.wav")
        x = resample_poly(x, SR, sr)
        x = filt(x, "highpass", 75)
        x = x + 0.14 * filt(x, "highpass", 4200)
        x = np.tanh(x * 1.7) / 1.7  # presence, then gentle compression
        put(voice, t + v["at"] / 1000, x, 0, 1.55)
room = echo(voice, 0.023, 0.10)
voice = 0.94 * voice + 0.06 * room
talk = np.abs(voice).max(axis=1)
a = np.exp(-1 / (0.012 * SR))
hold = np.maximum.reduceat(talk, np.arange(0, n, 480))
env = np.zeros(len(hold))
g = 0.0
for i, v in enumerate(hold):
    g = max(v, g * 0.93)
    env[i] = g
duck = np.interp(
    np.arange(n),
    np.arange(len(env)) * 480,
    np.convolve(1 - 0.62 * np.minimum(env * 5, 1), np.ones(5) / 5, "same"),
)[:, None]
fade = np.minimum(np.arange(n) / SR / 0.6, 1) * np.clip((total - np.arange(n) / SR) / 1.6, 0, 1)
bed = (
    (music * 0.62 + drums * 0.55) * duck
    + accents * 0.75 * (0.1 + 0.9 * duck)
    + effects * 0.62 * (0.2 + 0.8 * duck)
)
master = (bed + voice) * fade[:, None]
master = np.tanh(master * 1.05 / max(1e-6, np.percentile(np.abs(master), 99.97)) * 0.92)
wav = folder / "mix.wav"
sf.write(wav, master[: int(total * SR)], SR, subtype="PCM_24")
listing = folder / "list.txt"
listing.write_text("".join(f"file '{(folder / (s['name'] + '.mp4')).as_posix()}'\n" for s in scenes))


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


# Sound, picture, then both together: encoding them in one go held 3 GB of memory.
sound, picture = folder / "sound.m4a", folder / "picture.mp4"
loud = "loudnorm=I=-15:TP=-1.2:LRA=9"
ffmpeg("-i", str(wav), "-af", loud, "-ar", "48000", "-c:a", "aac", "-b:a", "256k", str(sound))
small = ["-preset", "medium", "-crf", "18", "-threads", "4", "-x264-params", "rc-lookahead=20"]
source = ["-f", "concat", "-safe", "0", "-i", str(listing)]
ffmpeg("-threads", "2", *source, "-an", "-c:v", "libx264", *small, "-pix_fmt", "yuv420p", str(picture))
join = ["-c", "copy", "-map_metadata", "-1", "-movflags", "+faststart", "-shortest"]
ffmpeg("-i", str(picture), "-i", str(sound), *join, str(output))
# Captions for people who watch without sound.
lines = json.loads((here / "script.json").read_text(encoding="utf-8"))["lines"]
name = json.loads((here.parent / "src/receipt_reader/brand.json").read_text(encoding="utf-8"))["name"]
times = json.loads((here / "audio/times.json").read_text())


def stamp(s):
    return f"{int(s // 3600):02}:{int(s % 3600 // 60):02}:{int(s % 60):02}.{int(s % 1 * 1000):03}"


cues = [
    (t + v["at"] / 1000, times[v["line"]], lines[v["line"]].replace("{NAME}", name).replace("A P I", "API"))
    for s, t in zip(scenes, starts, strict=True)
    for v in s["voice"]
]
output.with_suffix(".vtt").write_text(
    "WEBVTT\n\n" + "\n".join(f"{stamp(t)} --> {stamp(t + d + 0.15)}\n{text}\n" for t, d, text in cues),
    encoding="utf-8",
)
print(f"{total:.1f} s, {len(cues)} spoken lines, {output.stat().st_size / 1e6:.1f} MB")
