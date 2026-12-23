"""Speak every line of script.json. Usage: voice.py MODEL VOICES [line ...]"""

import ctypes
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

if sys.platform == "win32":
    ctypes.windll.kernel32.SetPriorityClass(
        ctypes.c_void_p(ctypes.windll.kernel32.GetCurrentProcess()), 0x8000
    )
here = Path(__file__).parent
script = json.loads((here / "script.json").read_text(encoding="utf-8"))
name = json.loads((here.parent / "src/receipt_reader/brand.json").read_text(encoding="utf-8"))["name"]
k = Kokoro(sys.argv[1], sys.argv[2])
only = set(sys.argv[3:])
times = {}
for key, text in script["lines"].items():
    out = here / "audio" / f"{key}.wav"
    if not only or key in only:
        audio, rate = k.create(
            text.replace("{NAME}", name), voice=script["voice"], speed=script.get("speed", 1.0), lang="en-us"
        )
        loud = np.flatnonzero(np.abs(audio) > 0.01)
        audio = audio[max(0, loud[0] - 600) : loud[-1] + 2400]
        audio = audio * (0.1 / np.sqrt(np.mean(audio[np.abs(audio) > 0.01] ** 2)))
        sf.write(out, np.clip(audio, -0.98, 0.98), rate)
    times[key] = round(sf.info(out).duration, 2)
(here / "audio/times.json").write_text(json.dumps(times, indent=1))
print(json.dumps(times), "total", round(sum(times.values()), 1))
