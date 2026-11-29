"""Is the narration clear, and are the effects audible? Reads the stems.

    video/audio/.venv/bin/python video/audio/check_mix.py
"""
import json
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SR = 48000
tl = json.loads((ROOT / "src/timeline.json").read_text())
voice = json.loads((ROOT / "data/voice.json").read_text())


def load(name):
    with wave.open(str(ROOT / "out/stems" / f"{name}.wav"), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").reshape(-1, 2).mean(axis=1) / 32768


stems = {k: load(k) for k in ("music", "effects", "voice")}
db = lambda x: 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)

gaps = []
for line in voice["lines"]:
    i, j = line["globalStart"] * SR // 30, (line["globalStart"] + line["end"] - line["start"]) * SR // 30
    speaking = np.abs(stems["voice"][i:j]) > 0.01
    bed = (stems["music"] + stems["effects"])[i:j]
    gaps.append((db(stems["voice"][i:j][speaking]) - db(bed), line["id"]))
gaps.sort()
print("narration above music+effects, per phrase (dB): worst %s · median %.1f" % (", ".join(f"{n} {g:.1f}" for g, n in gaps[:5]), np.median([g for g, _ in gaps])))

step = SR // 20
print("\nact                      music median   effect peaks   effect hits above music")
start = 0
for a in tl["acts"]:
    i, j = start * SR // 30, (start + a["frames"]) * SR // 30
    start += a["frames"]
    frames = lambda x: np.array([db(x[k:k + step]) for k in range(i, j - step, step)])
    m, e = frames(stems["music"]), frames(stems["effects"])
    audible = e > np.maximum(m, -55) + 1
    hits = int(np.sum(audible[1:] & ~audible[:-1]))
    print(f"{a['name']:24s} {np.median(m):9.1f} {np.percentile(e, 98):14.1f} {hits:14d}")
silent = [t for t in (1.0, 3.0, 179.9) if db(sum(stems.values())[int(t * SR):int(t * SR) + step]) > -50]
eclipse = db(stems["music"][int(97.0 * SR):int(99.5 * SR)])
print(f"\nmusic during the correction (97.0-99.5s): {eclipse:.1f} dBFS")
