"""Narration: one audio file per phrase, so caption timing is exact by construction.

    video/audio/.venv/bin/python video/audio/voice.py

A take named audio/takes/<id>.wav (48 kHz mono 16-bit) replaces the temporary macOS
voice for that phrase. Writes data/voice.json, out/anticipate.srt, out/narration.md.
"""
from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SR = 48000
GAP = 5  # frames of breath between phrases
VOICE, RATE = "Daniel", "176"


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getnchannels() == 1 and w.getsampwidth() == 2, path
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768


def write_wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def srt_time(frame, fps):
    ms = round(frame * 1000 / fps)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def main():
    timeline = json.loads((ROOT / "src/timeline.json").read_text())
    lines = json.loads((ROOT / "audio/script.json").read_text())
    fps = timeline["fps"]
    starts = [sum(a["frames"] for a in timeline["acts"][:i]) for i in range(len(timeline["acts"]))]
    out_dir = ROOT / "public/audio/voice"
    out_dir.mkdir(parents=True, exist_ok=True)

    result, prev_end, problems, temporary = [], {}, [], 0
    for line in lines:
        take = ROOT / "audio/takes" / f"{line['id']}.wav"
        spoken = line.get("say") or line["text"].replace("*", "")
        if take.exists():
            x = read_wav(take)
        else:
            temporary += 1
            aiff, wav = out_dir / f"{line['id']}.aiff", out_dir / f"{line['id']}.raw.wav"
            subprocess.run(["say", "-v", VOICE, "-r", RATE, "-o", str(aiff), spoken], check=True)
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "1", str(aiff), str(wav)], check=True)
            x = read_wav(wav)
            aiff.unlink()
            wav.unlink()
        loud = np.flatnonzero(np.abs(x) > 0.008)
        x = x[max(0, loud[0] - 480): loud[-1] + 2400]
        write_wav(out_dir / f"{line['id']}.wav", x)

        act = line["act"]
        length = math.ceil(len(x) / SR * fps)
        start = max(line["at"], prev_end.get(act, -GAP) + GAP)
        end = start + length
        prev_end[act] = end
        if start > line["at"]:
            print(f"  {line['id']}: moved {start - line['at']} frames later to avoid overlap")
        if end > timeline["acts"][act - 1]["frames"] - 4:
            problems.append(f"{line['id']} ends at {end}, past act {act} ({timeline['acts'][act - 1]['frames']})")
        result.append({"id": line["id"], "act": act, "start": start, "end": end, "text": line["text"], "spoken": spoken})
    if problems:
        raise SystemExit("\n".join(problems))

    for i, r in enumerate(result):
        nxt = result[i + 1] if i + 1 < len(result) and result[i + 1]["act"] == r["act"] else None
        r["captionFrom"] = max(0, r["start"] - 3)
        limit = timeline["acts"][r["act"] - 1]["frames"]
        r["captionTo"] = min(nxt["start"] - 3 if nxt else limit, r["end"] + 14)
        r["globalStart"] = starts[r["act"] - 1] + r["start"]

    label = ROOT / "audio/takes/voice.txt"
    takes = label.read_text(encoding="utf-8").strip() if label.exists() else "recorded takes"
    engine = "temporary macOS voice" if temporary == len(lines) else (f"mixed, temporary on {temporary} lines" if temporary else takes)
    (ROOT / "data/voice.json").write_text(json.dumps({"engine": engine, "lines": result}, indent=1))
    (ROOT / "out").mkdir(exist_ok=True)
    srt = []
    for i, r in enumerate(result, 1):
        s = starts[r["act"] - 1]
        srt.append(f"{i}\n{srt_time(s + r['captionFrom'], fps)} --> {srt_time(s + r['captionTo'], fps)}\n{r['text'].replace('*', '')}\n")
    (ROOT / "out/anticipate.srt").write_text("\n".join(srt), encoding="utf-8")
    md = ["# Narration", ""]
    for n, a in enumerate(timeline["acts"], 1):
        md += [f"## {a['name']}", ""]
        md += [f"- {srt_time(r['globalStart'], fps)[3:8]}  " + r["text"].replace("*", "") for r in result if r["act"] == n] or ["- (no narration)"]
        md.append("")
    (ROOT / "out/narration.md").write_text("\n".join(md), encoding="utf-8")
    words = sum(len(r["spoken"].split()) for r in result)
    spoken_s = sum(r["end"] - r["start"] for r in result) / fps
    print(f"{len(result)} phrases · {words} words · {spoken_s:.1f}s of speech in 180s · engine: {engine}")


if __name__ == "__main__":
    main()
