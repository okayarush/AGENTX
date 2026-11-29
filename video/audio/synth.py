"""Original ambient score and sound design, synthesised from scratch.

    video/audio/.venv/bin/python video/audio/synth.py

Every effect is cued from the same frames, trace steps and captured element positions
the pictures use. Reads src/timeline.json, data/{runs,capture,voice}.json; writes
public/audio/soundtrack.wav (48 kHz stereo) and out/stems/{music,effects,voice}.wav.
Nothing here is sampled from anyone else's recording.
"""
from __future__ import annotations

import json
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

# ───── mix controls ─────
MUSIC_DB = -25.0   # average level of the score where it plays
EFFECTS_DB = 4.5   # trim applied to the whole effects bus
VOICE_DB = -18.5   # level of each narration phrase
TARGET_LUFS = -16.0

ROOT = Path(__file__).resolve().parents[1]
SR = 48000
TL = json.loads((ROOT / "src/timeline.json").read_text())
RUNS = json.loads((ROOT / "data/runs.json").read_text())
STATES = json.loads((ROOT / "data/capture.json").read_text())
VOICE = json.loads((ROOT / "data/voice.json").read_text())
FPS = TL["fps"]
STARTS = [sum(a["frames"] for a in TL["acts"][:i]) for i in range(len(TL["acts"]))]
TOTAL = sum(a["frames"] for a in TL["acts"])
N = TOTAL * SR // FPS
rng = np.random.default_rng(11)


def at(act, frame=0):
    """seconds from the start of the film"""
    return (STARTS[act - 1] + frame) / FPS


# ───────────────────────── signal helpers ─────────────────────────
def t_(seconds):
    return np.arange(int(seconds * SR)) / SR


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def band_noise(seconds, lo, hi):
    n = int(seconds * SR)
    spec = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    spec *= 1 / (1 + (lo / np.maximum(f, 1)) ** 4) / (1 + (f / hi) ** 4)
    x = np.fft.irfft(spec, n)
    return x / (np.max(np.abs(x)) + 1e-9)


def decay(x, tau, attack=0.002):
    t = np.arange(len(x)) / SR
    return x * np.exp(-t / tau) * np.minimum(1, t / attack)


def sweep(f0, f1, seconds, curve=1.0):
    t = t_(seconds)
    f = f0 * (f1 / f0) ** ((t / seconds) ** curve)
    return np.sin(2 * np.pi * np.cumsum(f) / SR)


def place(out, sig, seconds):
    i = int(seconds * SR)
    if 0 <= i < len(out):
        out[i: i + len(sig)] += sig[: len(out) - i]
    return out


def convolve(x, ir):
    size = 1 << int(np.ceil(np.log2(len(x) + len(ir) - 1)))
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x) + len(ir) - 1]


def reverb(x, seconds, tau, lo=180, hi=6000):
    out = np.zeros((2, N))
    for ch in range(2):
        ir = band_noise(seconds, lo, hi) * np.exp(-t_(seconds) / tau)
        ir[: int(0.012 * SR)] = 0  # pre-delay
        ir /= np.sqrt(np.sum(ir ** 2))
        out[ch] = convolve(x[ch], ir)[:N]
    return out


class Bus:
    def __init__(self):
        self.x = np.zeros((2, N))
        self.send = np.zeros((2, N))
        self.count = 0

    def add(self, seconds, sig, gain=1.0, pan=0.0, wet=0.25):
        """sig is mono or (2, n); pan may be a number or a (from, to) sweep."""
        i = int(seconds * SR)
        if i >= N:
            return
        n = min(sig.shape[-1], N - i)
        p = np.linspace(pan[0], pan[1], n) if isinstance(pan, tuple) else pan
        left, right = np.sqrt((1 - p) / 2) * 1.414, np.sqrt((1 + p) / 2) * 1.414
        st = sig[:, :n] if sig.ndim == 2 else np.stack([sig[:n] * left, sig[:n] * right])
        self.x[:, i: i + n] += st * gain
        self.send[:, i: i + n] += st * gain * wet
        self.count += 1


# ───────────────────────── the score ─────────────────────────
CHORDS = {  # name: (bass note, upper notes), MIDI numbers
    "Dsus2": (38, [50, 57, 62, 64, 69]),
    "Dm9": (38, [50, 57, 60, 64, 65]),
    "Bbmaj7": (34, [46, 53, 57, 62, 65]),
    "Bbmaj9": (34, [46, 53, 57, 60, 62, 69]),
    "Fmaj9": (41, [53, 57, 60, 64, 67]),
    "Cadd9": (36, [48, 55, 62, 64, 67]),
    "Gm9": (31, [43, 50, 58, 62, 69]),
    "Asus4": (33, [45, 52, 57, 62, 64]),
    "Dmaj": (26, [38, 50, 57, 62, 66, 69, 76]),
}
ECLIPSE = at(4, TL["act4Words"][7])
RELIGHT = at(4, TL["act4Words"][9])
COMMIT3 = at(3, TL["act3Words"][15])
COMMIT4 = at(4, TL["act4Words"][13])
COMMIT5 = at(5, TL["act5Words"][12])
SEARCH3 = at(3, TL["act3Words"][11])
# (start, end, chord, level, brightness in Hz)
SCORE = [
    (5.5, at(1, 488), "Dsus2", .42, 520), (at(1, 488), 20.0, "Dm9", 1.0, 2300),
    (20.0, 26.4, "Dsus2", .55, 700), (26.4, 32.8, "Gm9", .55, 750), (32.8, 37.7, "Asus4", .66, 950), (37.7, 45.0, "Asus4", .45, 560),
    (45.0, 48.2, "Dm9", .7, 1000), (48.2, 53.0, "Bbmaj7", .72, 1200), (53.0, 57.8, "Fmaj9", .75, 1400), (57.8, SEARCH3, "Cadd9", .8, 1500),
    (SEARCH3, 67.4, "Dm9", .85, 1800), (67.4, COMMIT3, "Gm9", .85, 1700), (COMMIT3, 76.1, "Fmaj9", 1.0, 2600), (76.1, 80.0, "Cadd9", .65, 1300),
    (80.0, 88.0, "Dm9", .5, 750), (88.0, ECLIPSE + 0.6, "Gm9", .56, 900),
    (RELIGHT, 104.0, "Fmaj9", .45, 950), (104.0, COMMIT4, "Asus4", .6, 1200), (COMMIT4, at(4, 932), "Bbmaj9", 1.0, 2800), (at(4, 932), 115.0, "Dm9", .75, 1400),
    (115.0, 118.84, "Fmaj9", .72, 1300), (118.84, 122.68, "Cadd9", .74, 1400), (122.68, 126.5, "Dm9", .8, 1600), (126.5, COMMIT5, "Bbmaj7", .85, 1700),
    (COMMIT5, at(5, 590), "Fmaj9", .95, 2300), (at(5, 590), at(5, 760), "Bbmaj9", .95, 2500), (at(5, 760), 145.0, "Gm9", .6, 950),
    (145.0, 148.2, "Dm9", .7, 1200), (148.2, 151.4, "Bbmaj7", .75, 1400), (151.4, 154.6, "Fmaj9", .8, 1600), (154.6, 157.8, "Cadd9", .85, 1800), (157.8, 161.0, "Dm9", .85, 1900), (161.0, 165.0, "Bbmaj7", .7, 1300),
    (165.0, at(7, 100), "Bbmaj9", .65, 1200), (at(7, 100), at(7, 214), "Cadd9", .85, 2000), (at(7, 214), at(7, 300), "Gm9", .85, 1700), (at(7, 300), 178.6, "Dmaj", 1.0, 3000),
]


def pad(notes, seconds, brightness, attack=1.1, release=1.9):
    length = seconds + release
    t = t_(length)
    env = np.minimum(1, t / attack) ** 1.4
    env *= np.where(t > seconds, np.cos(np.clip((t - seconds) / release, 0, 1) * np.pi / 2) ** 2, 1)
    out = np.zeros((2, len(t)))
    for n, note in enumerate(notes):
        f = hz(note)
        for voice, detune in enumerate((0.9975, 1.0, 1.0026)):
            wave_ = np.zeros(len(t))
            for k in range(1, 12):
                if k * f > 5200:
                    break
                amp = k ** -1.15 / (1 + (k * f / brightness) ** 4)
                if amp < 0.004:
                    continue
                phase = rng.uniform(0, 2 * np.pi)
                breathe = 1 + 0.3 * np.sin(2 * np.pi * rng.uniform(0.05, 0.22) * t + phase)
                wave_ += amp * breathe * np.sin(2 * np.pi * f * detune * k * t + phase)
            pan = (-0.75, (n % 3 - 1) * 0.25, 0.75)[voice]
            out[0] += wave_ * np.sqrt((1 - pan) / 2)
            out[1] += wave_ * np.sqrt((1 + pan) / 2)
    return out * env / len(notes)


def bass(note, seconds):
    t = t_(seconds + 0.8)
    f = hz(note)
    env = np.minimum(1, t / 0.5) * np.where(t > seconds, np.clip(1 - (t - seconds) / 0.8, 0, 1), 1)
    return (np.sin(2 * np.pi * f * t) + 0.28 * np.sin(4 * np.pi * f * t) + 0.08 * np.sin(6 * np.pi * f * t)) * env


def pluck(note, tau=0.26):
    t = t_(tau * 5)
    f = hz(note)
    mod = 1.8 * np.exp(-t / 0.07) * np.sin(2 * np.pi * f * 3.003 * t)
    return decay(np.sin(2 * np.pi * f * t + mod) + 0.25 * np.sin(4 * np.pi * f * t) * np.exp(-t / 0.1), tau, 0.004)


def bell(note, seconds=3.0):
    t = t_(seconds)
    f = hz(note)
    x = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d) for r, a, d in ((1, 1, 1.1), (2.0, .35, .6), (2.76, .22, .35), (5.4, .07, .12)))
    return x * np.minimum(1, t / 0.004)


def chord_at(seconds):
    for a, b, name, *_ in SCORE:
        if a <= seconds < b:
            return CHORDS[name]
    return CHORDS["Dm9"]


music, arps, drums = Bus(), Bus(), Bus()
for a, b, name, level, brightness in SCORE:
    low, upper = CHORDS[name]
    music.add(a, pad(upper, b - a, brightness), 0.5 * level, wet=0.55)
    music.add(a, bass(low, b - a), 0.12 * level, wet=0.05)
    if brightness > 1500:  # a high shimmer on the open, bright moments
        music.add(a, pad([upper[-1] + 12, upper[-2] + 24], b - a, 5200, attack=2.2, release=2.6), 0.11 * level, wet=0.9)


def arpeggio(start, end, step, gain, rise=0.0, octave=12, pattern=(0, 2, 3, 1, 4, 2, 3, 1)):
    i, t = 0, start
    while t < end - 0.05:
        upper = chord_at(t)[1]
        progress = (t - start) / (end - start)
        accent = 1.25 if i % 4 == 0 else (0.8 if i % 2 else 1.0)
        arps.add(t, pluck(upper[pattern[i % len(pattern)] % len(upper)] + octave), gain * accent * (1 + rise * progress), pan=0.5 * np.sin(i * 1.7), wet=0.45)
        i, t = i + 1, t + step


arpeggio(20.8, 37.2, 1.6, 0.035, rise=0.8, pattern=(3,))                      # act 2: a lonely repeated note
arpeggio(at(3, TL["act3Words"][0]), SEARCH3, 0.4, 0.045, rise=0.7)             # act 3: builds with the words
arpeggio(SEARCH3, COMMIT3, 0.4, 0.075, rise=0.2)
arpeggio(COMMIT3 + 1.2, 79.2, 0.8, 0.045)
arpeggio(81.6, ECLIPSE - 0.3, 1.6, 0.045, pattern=(2,))                       # act 4: stripped to one note
arpeggio(RELIGHT + 0.4, COMMIT4 - 0.2, 0.8, 0.045, rise=0.6, pattern=(0, 2))
arpeggio(115.8, 122.68, 0.4, 0.05, rise=0.3)                                  # act 5
arpeggio(122.68, COMMIT5, 0.4, 0.068, rise=0.2)
arpeggio(COMMIT5 + 1.2, 144.0, 0.8, 0.045)
arpeggio(146.4, 151.4, 0.4, 0.055, rise=0.3)                                  # act 6: doubles in pace
arpeggio(151.4, 163.4, 0.2, 0.05, rise=0.35, pattern=(0, 2, 4, 1, 3, 2, 4, 3))
arpeggio(at(7, 100), at(7, 290), 0.4, 0.032, rise=1.0, octave=24)


def motif(seconds, notes=(74, 81, 88), gain=0.13):
    """the three rising notes that mean 'it knew before you finished'"""
    for i, note in enumerate(notes):
        music.add(seconds + i * 0.26, bell(note), gain * (0.85 + 0.15 * i), pan=-0.35 + 0.35 * i, wet=0.8)


motif(at(1, 494))
motif(COMMIT3 + 0.05)
motif(COMMIT4 + 0.05)
motif(COMMIT5 + 0.05)
motif(at(5, 598), (77, 84, 91), 0.09)
motif(at(7, 304), (74, 81, 90), 0.16)
music.add(at(7, 340), bell(93, 3.2), 0.05, wet=0.9)

# percussion, only where the system is working
kicks = []
kick = decay(np.sin(2 * np.pi * np.cumsum(44 + 70 * np.exp(-t_(0.5) / 0.035)) / SR), 0.11)
hat = decay(band_noise(0.09, 6500, 13000), 0.018)
rim = decay(band_noise(0.12, 1200, 3600), 0.022)
for start, end, level in ((SEARCH3, COMMIT3, .9), (122.68, COMMIT5, .8), (148.2, 163.4, 1.0)):
    beats = int((end - start) / 0.8)
    for b in range(beats):
        t = start + b * 0.8
        drums.add(t, kick, 0.20 * level, wet=0.05)
        kicks.append(t)
        drums.add(t + 0.4, hat, 0.045 * level, pan=0.3, wet=0.25)
        drums.add(t + 0.6, hat, 0.02 * level, pan=-0.3, wet=0.25)
        if b % 2 == 1:
            drums.add(t, rim, 0.045 * level, pan=-0.15, wet=0.5)

# moving air under everything
air = Bus()
for ch_seed, pan in ((0, -0.8), (1, 0.8)):
    loop = band_noise(13 + ch_seed, 350, 2400)
    tiled = np.tile(loop, int(np.ceil(N / len(loop))))[:N]
    swell_ = 0.65 + 0.35 * np.sin(2 * np.pi * (0.045 + 0.013 * ch_seed) * np.arange(N) / SR)
    air.add(0, tiled * swell_, 0.011, pan=pan, wet=0.4)

# ───────────────────────── effects ─────────────────────────
fx = Bus()


def tick(bright=1.0):
    return decay(band_noise(0.04, 1800 * bright, 7000 * bright), 0.006, 0.0004)


def key_click():
    """a mechanical key: switch click, then the body's thock"""
    out = np.zeros(int(0.12 * SR))
    place(out, tick(rng.uniform(0.9, 1.4)), 0)
    place(out, decay(np.sin(2 * np.pi * rng.uniform(150, 230) * t_(0.07)), 0.012) * 0.9, 0.004)
    place(out, tick(rng.uniform(0.5, 0.7)) * 0.35, 0.062)
    return out


def blip(f, tau=0.03):
    t = t_(tau * 6)
    return decay(np.sin(2 * np.pi * f * t) + 0.2 * np.sin(4 * np.pi * f * t), tau, 0.002)


def word_tone(pitch):
    out = np.zeros(int(0.16 * SR))
    place(out, blip(pitch, 0.024) * 0.6, 0)
    place(out, tick(0.7) * 0.5, 0)
    return out


def slot_click():
    out = np.zeros(int(0.2 * SR))
    for when, pitch in ((0.0, 1180), (0.055, 1760)):
        place(out, blip(pitch, 0.014), when)
        place(out, tick(1.1) * 0.7, when)
    return out


def chirp(up=True):
    out = np.zeros(int(0.35 * SR))
    for i, f in enumerate((1320, 1760, 2349) if up else (2349, 1760, 1175)):
        place(out, blip(f, 0.012) * (0.6 + 0.2 * i), i * 0.045)
    return out


def whoosh(seconds, up=True, lo=180, hi=7000):
    """air passing: four noise bands that light up in turn"""
    edges = np.geomspace(lo, hi, 5)
    t = t_(seconds) / seconds
    out = np.zeros(len(t))
    for i in range(4):
        centre = 0.25 + 0.17 * (i if up else 3 - i)
        out += band_noise(seconds, edges[i], edges[i + 1]) * np.exp(-((t - centre) / 0.19) ** 2) * (1 - 0.12 * i)
    return out * np.sin(np.pi * t) ** 0.7


def zip_light():
    t = t_(0.5)
    tone = sweep(620, 2600, 0.5, 0.6) * np.sin(np.pi * t / 0.5) ** 2 * 0.35
    return tone + whoosh(0.5, True, 900, 9000) * 0.65


def search_pulse():
    a = decay(sweep(180, 540, 0.9, 0.5), 0.28, 0.02)
    b = decay(np.sin(2 * np.pi * 1080 * t_(0.9)), 0.16, 0.08) * 0.35
    out = a + b
    for k in (1, 2):  # sonar returns
        place(out, decay(np.sin(2 * np.pi * 1080 * t_(0.35)), 0.07) * 0.3 / k, 0.22 * k)
    return out


def chord(notes, seconds=2.8, attack=0.04, tau=1.1):
    t = t_(seconds)
    x = sum(np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2.003 * t) + 0.12 * np.sin(2 * np.pi * f * 3.01 * t) for f in notes)
    return decay(x / len(notes), tau, attack) * np.minimum(1, (seconds - t) / 0.2)


def chime(base=1318.5):
    t = t_(1.8)
    x = sum(a * np.sin(2 * np.pi * base * r * t) * np.exp(-t / d) for r, a, d in ((1, 1, .6), (1.59, .6, .45), (2.37, .4, .3), (3.77, .2, .18)))
    return x * np.minimum(1, t / 0.003) / 2


def impact(weight=1.0):
    t = t_(2.8)
    low = np.sin(2 * np.pi * np.cumsum(34 + 90 * np.exp(-t / 0.07)) / SR) * np.exp(-t / (0.7 * weight))
    out = low.copy()
    place(out, decay(band_noise(0.6, 40, 900), 0.1) * 0.55, 0)
    place(out, decay(band_noise(0.9, 2000, 9000), 0.2) * 0.07, 0)
    return out * np.minimum(1, t / 0.002)


def knock(pitch=150):
    t = t_(0.35)
    return decay(np.sin(2 * np.pi * pitch * t) + 0.4 * np.sin(2 * np.pi * pitch * 2.7 * t), 0.05)


def riser(seconds, lo=200, hi=6000):
    t = t_(seconds)
    env = (t / seconds) ** 2.4 * np.minimum(1, (seconds - t) / 0.05)
    return (whoosh(seconds, True, lo, hi) * 0.5 + band_noise(seconds, lo * 2, hi) * 0.4 + sweep(60, 240, seconds, 1.6) * 0.45) * env


def sparkle(seconds=1.4, count=45):
    out = np.zeros(int(seconds * SR))
    for _ in range(count):
        g = blip(rng.uniform(2000, 7200), rng.uniform(0.008, 0.035)) * rng.uniform(0.08, 0.3)
        place(out, g, rng.uniform(0, seconds - 0.25))
    return out


def glass_break():
    out = sparkle(3.4, 150)
    for _ in range(14):
        base = rng.uniform(1400, 3800)
        place(out, chime(base)[: int(0.7 * SR)] * rng.uniform(0.06, 0.18), rng.uniform(0, 2.4))
    return out


def slash():
    t = t_(0.9)
    ring = sum(np.sin(2 * np.pi * f * t) * np.exp(-t / d) for f, d in ((2217, .22), (3349, .16), (4786, .1))) / 3
    out = ring * 0.6 * np.minimum(1, t / 0.01)
    place(out, whoosh(0.28, False, 1500, 11000) * 1.2, 0)
    return out


def glitch():
    out = np.zeros(int(0.5 * SR))
    grain = band_noise(0.025, 300, 5000) * 0.8 + blip(180, 0.02)[: int(0.025 * SR)]
    for i, when in enumerate((0.0, 0.045, 0.09, 0.17, 0.2, 0.31)):
        place(out, grain * (1 - i * 0.12), when)
    return out


def buzz(f=104, seconds=0.5):
    t = t_(seconds)
    return decay(sum(np.sin(2 * np.pi * f * k * t) / k for k in (1, 3, 5, 7)), 0.2, 0.008)


def latch(opening=False):
    out = np.zeros(int(0.6 * SR))
    for i, f in enumerate((240, 330, 460) if opening else (420, 260)):
        place(out, knock(f)[: int(0.12 * SR)], i * 0.07)
        place(out, tick(0.9) * 0.8, i * 0.07)
    place(out, chime(2093 if opening else 1046)[: int(0.4 * SR)] * 0.35, 0.14)
    return out


def hum(seconds):
    t = t_(seconds)
    x = np.sin(2 * np.pi * 110 * t) + 0.5 * np.sin(2 * np.pi * 165.4 * t) + 0.25 * np.sin(2 * np.pi * 331 * t)
    return x * (0.75 + 0.25 * np.sin(2 * np.pi * 6.5 * t)) * np.clip(np.minimum(t / 0.5, (seconds - t) / 0.25), 0, 1) / 1.75


def counting(seconds=0.55):
    out = np.zeros(int((seconds + 0.2) * SR))
    when, gap = 0.0, 0.025
    while when < seconds:
        place(out, blip(2100 + 600 * when, 0.006) * 0.6, when)
        when, gap = when + gap, gap * 1.18
    place(out, slot_click() * 0.8, seconds)
    return out


def heartbeat():
    out = np.zeros(int(0.6 * SR))
    place(out, knock(58), 0)
    place(out, knock(52) * 0.6, 0.2)
    return out


def x_pan(x):
    return float(np.clip((x - 882) / 882, -1, 1)) * 0.7


def streamed_run(act, key, frames):
    """words, threads of light, slot fills, new cards, searches, refinements and commits"""
    prev = None
    for i, step in enumerate(RUNS[key]["steps"]):
        t = at(act, frames[i])
        state, before = STATES[key][i + 1], STATES[key][i]
        word_pan = x_pan(state["words"][i]["x"] + state["words"][i]["w"] / 2)
        fx.add(t, key_click(), 0.17, pan=word_pan, wet=0.12)
        fx.add(t + 0.01, word_tone(587.33 * 2 ** ((0, 3, 7, 10)[i % 4] / 12)), 0.10, pan=word_pan, wet=0.35)
        for k in step["changed_slots"]:
            slot_pan = x_pan(state["slots"][k]["x"] + state["slots"][k]["w"] / 2)
            fx.add(t + 0.10, zip_light(), 0.16, pan=(word_pan, slot_pan), wet=0.4)
            fx.add(t + 0.52, slot_click(), 0.20, pan=slot_pan, wet=0.3)
        seen = {c["id"] for c in before["cards"]}
        for j, card in enumerate(state["cards"]):
            if card["id"] not in seen:
                fx.add(t + 0.12 + j * 0.07, blip(1568 * 2 ** (j * 3 / 12), 0.045), 0.085, pan=x_pan(card["x"] + card["w"] / 2), wet=0.7)
        if step["searched_this_step"]:
            fx.add(t + 0.08, search_pulse(), 0.30, wet=0.6)
            fx.add(t + 0.02, whoosh(0.9, True, 150, 4000), 0.16, wet=0.5)
        elif prev and len(step["candidate_ids"]) < len(prev["candidate_ids"]):
            fx.add(t + 0.1, chord([880, 659.25], 0.8, 0.01, 0.2), 0.17, wet=0.6)
            fx.add(t + 0.1, whoosh(0.7, False), 0.12, wet=0.4)
        if step["commit"]:
            fx.add(t - 0.55, riser(0.55, 400, 8000), 0.20, wet=0.4)
            fx.add(t, chord([146.83, 293.66, 369.99, 440, 659.25], 3.4, 0.015, 1.3), 0.40, wet=0.65)
            fx.add(t, impact(0.6), 0.30, wet=0.2)
            fx.add(t + 0.05, chime(1174.7), 0.17, wet=0.7)
            fx.add(t + 0.1, sparkle(1.6), 0.18, wet=0.7)
        prev = step


def annotation(act, frame, hot=False):
    fx.add(at(act, frame), chirp(True), 0.13 if hot else 0.09, pan=0.0, wet=0.45)
    fx.add(at(act, frame), whoosh(0.5, True, 600, 5000), 0.07, pan=(-0.4, 0.4), wet=0.3)


def camera(act, frames):
    """a soft breath of air each time the virtual camera moves"""
    for i, f in enumerate(frames):
        side = 0.6 if i % 2 else -0.6
        fx.add(at(act, f) - 0.05, whoosh(1.25, i % 2 == 0, 120, 3200), 0.15, pan=(-side, side), wet=0.35)


def cut(seconds, gain=0.2):
    """into each dip through black"""
    fx.add(seconds - 0.7, riser(0.7, 250, 7000), gain, wet=0.5)
    fx.add(seconds, impact(0.35), gain * 1.1, wet=0.4)


for boundary in (at(2), at(4), at(5), at(6), at(7)):
    cut(boundary)

# 1 · the question
for f in (0, 34, 68):
    fx.add(at(1, f), key_click(), 0.28, wet=0.15)
for start, text in TL["act1Lines"]:
    for i, ch in enumerate(text):
        fx.add(at(1, start + i * TL["act1FramesPerChar"]) + rng.uniform(-0.012, 0.012), key_click(), 0.10 if ch == " " else rng.uniform(0.17, 0.25), pan=-0.3 + 0.6 * i / len(text), wet=0.2)
    fx.add(at(1, start - 4), whoosh(0.7, True, 200, 2600), 0.08, wet=0.6)
fx.add(at(1, 326), zip_light(), 0.2, pan=(-0.8, 0.8), wet=0.7)                 # the horizon line draws
fx.add(at(1, 326), sweep(240, 1500, 1.9, 0.8) * np.sin(np.pi * t_(1.9) / 1.9) ** 2, 0.045, pan=(-0.8, 0.8), wet=0.8)
fx.add(at(1, 370), riser(at(1, 488) - at(1, 370), 120, 5000), 0.34, wet=0.45)
fx.add(at(1, 436), whoosh(0.9, False), 0.18, wet=0.5)                          # words dissolve
fx.add(at(1, 452), zip_light(), 0.14, pan=(-0.7, 0.0), wet=0.6)                # the two strokes of the mark slide in
fx.add(at(1, 456), zip_light(), 0.14, pan=(0.7, 0.0), wet=0.6)
fx.add(at(1, 488), impact(1.3), 0.82, wet=0.4)
fx.add(at(1, 490), chime(1760), 0.22, wet=0.8)
fx.add(at(1, 494), sparkle(2.0, 60), 0.2, wet=0.8)
fx.add(at(1, 522), blip(1175, 0.18), 0.09, wet=0.8)                            # tagline

# 2 · the problem
n = len(RUNS["intelligence"]["words"])
fx.add(at(2, 20), chirp(False), 0.09, wet=0.4)
for i in range(n):
    f = TL["act2"]["firstWord"] + (i - 0.2) * TL["act2"]["perWord"] + 1
    fx.add(at(2, f), key_click(), 0.18, pan=-0.5 + i / n, wet=0.08)
    fx.add(at(2, f), knock(420), 0.08, wet=0.05)
    fx.add(at(2, f + TL["act2"]["perWord"] / 2), tick(0.6), 0.07, wet=0.2)     # a waiting clock
end = TL["act2"]["firstWord"] + n * TL["act2"]["perWord"] + 20
fx.add(at(2, end - 40), riser(40 / FPS, 200, 3000), 0.18, wet=0.4)
for i in range(RUNS["intelligence"]["baseline"]["searches"]):
    fx.add(at(2, end + i * 9), knock(120 - i * 4), 0.40, pan=0.55, wet=0.2)
    fx.add(at(2, end + i * 9), buzz(150 - i * 9, 0.22), 0.07, pan=0.55, wet=0.2)
fx.add(at(2, 622), glass_break(), 0.34, wet=0.65)
fx.add(at(2, 625), whoosh(2.6, True, 120, 8000), 0.28, pan=(0.0, 0.0), wet=0.5)

# 3 · the intelligence
fx.add(at(3, 0), whoosh(1.55, False, 200, 7000), 0.26, pan=(0.7, -0.2), wet=0.5)   # tiles gather
fx.add(at(3, 0), sparkle(1.6, 50), 0.16, wet=0.6)
fx.add(at(3, 38), whoosh(1.4, True, 90, 2200), 0.24, wet=0.4)                      # the window rises
fx.add(at(3, 54), riser(1.75, 500, 9000), 0.18, wet=0.4)                           # the sentence docks
fx.add(at(3, 108), latch(opening=True), 0.22, wet=0.5)
fx.add(at(3, 110), impact(0.4), 0.26, wet=0.35)
streamed_run(3, "intelligence", TL["act3Words"])
camera(3, (228, 292, 378, 456, 510, 580, 700, 790))
for f in (150, 300, TL["act3Words"][11], TL["act3Words"][13], TL["act3Words"][15]):
    annotation(3, f, hot=f >= 540)
fx.add(at(3, 560), sparkle(2.0, 110), 0.17, wet=0.7)                               # catalogue field unfurls
for i in range(5):
    fx.add(at(3, 590 + i * 5), blip(hz(76 + (0, 3, 7, 10, 12)[i]), 0.09), 0.13, pan=-0.5 + i * 0.25, wet=0.8)
for i in range(4):
    fx.add(at(3, TL["act3Words"][13] + 3 + i * 4), blip(hz(76 - i * 4), 0.07), 0.09, pan=0.5 - i * 0.2, wet=0.6)
fx.add(COMMIT3 + 0.5, whoosh(1.6, True, 300, 9000), 0.14, pan=(-0.7, 0.8), wet=0.6)  # light breaks before the end

# 4 · the moment of truth
w4 = TL["act4Words"]
steps4 = RUNS["truth"]["steps"]
streamed_run(4, "truth", w4)
camera(4, (310, 432, 560, 640, 740))
for i in range(6, len(steps4)):  # the confidence trace, heard: pitch follows the value
    c = steps4[i]["confidence"]
    fx.add(at(4, w4[i]) + 0.16, blip(220 * 2 ** (c * 2), 0.11) if c > 0 else buzz(82, 0.7), 0.11 if c > 0 else 0.2, pan=-0.6 + 1.2 * i / len(steps4), wet=0.55)
fx.add(at(4, w4[6] + 14), latch(), 0.24, wet=0.5)                                   # the gate closes
fx.add(at(4, w4[6] + 18), hum((w4[7] - w4[6] - 18) / FPS), 0.10, wet=0.2)
for f, hot in ((w4[6] + 12, False), (w4[8] + 4, True), (w4[9] + 6, True), (w4[9] + 20, False), (w4[13], True)):
    annotation(4, f, hot)
fx.add(ECLIPSE, glitch(), 0.34, wet=0.2)
fx.add(ECLIPSE + 0.05, decay(sweep(330, 36, 1.7, 0.35), 0.55), 0.52, wet=0.5)       # power falls away
fx.add(at(4, w4[8] + 2), chord([233.08, 246.94], 1.8, 0.01, 0.55), 0.24, wet=0.7)
fx.add(RELIGHT - 0.85, chime(1567.98)[::-1] * 1.0, 0.22, wet=0.5)
fx.add(RELIGHT - 0.7, riser(0.7, 500, 9000), 0.22, wet=0.4)
fx.add(RELIGHT, slash(), 0.34, pan=(-0.5, 0.4), wet=0.5)                            # the blade
fx.add(RELIGHT + 0.1, chime(1567.98), 0.34, wet=0.75)
fx.add(RELIGHT + 0.25, sparkle(1.6), 0.15, wet=0.7)
for f in range(w4[9] + 45, w4[13] - 12, 30):
    fx.add(at(4, f), heartbeat(), 0.32, wet=0.12)
fx.add(at(4, w4[9] + 40), hum((w4[13] - w4[9] - 40) / FPS), 0.08, wet=0.2)
fx.add(COMMIT4 - 0.02, latch(opening=True), 0.34, wet=0.55)                          # the gate opens
fx.add(COMMIT4, whoosh(1.8, True, 150, 10000), 0.26, wet=0.6)
fx.add(at(4, 905), riser(0.9, 150, 6000), 0.28, wet=0.4)
fx.add(at(4, 932), impact(1.0), 0.46, wet=0.5)
fx.add(at(4, 968), impact(1.4), 0.66, wet=0.5)
fx.add(at(4, 968), chime(587.33), 0.16, wet=0.8)

# 5 · knowing when to act
streamed_run(5, "timing", TL["act5Words"])
steps5 = RUNS["timing"]["steps"]
for i, s in enumerate(steps5):  # lane pills pop at a pitch per lane
    before = steps5[i - 1] if i else None
    lane = 3 if s["commit"] else 1 if s["searched_this_step"] else 2 if before and len(before["candidate_ids"]) > len(s["candidate_ids"]) and s["candidate_ids"] else 0
    fx.add(at(5, TL["act5Words"][i] + 2), blip((330, 660, 880, 1320)[lane], 0.04), 0.07 if lane == 0 else 0.15, pan=-0.7 + 1.4 * i / len(steps5), wet=0.4)
for f in (TL["act5Words"][3], TL["act5Words"][8], TL["act5Words"][10], TL["act5Words"][12]):
    annotation(5, f, hot=True)
fx.add(at(5, 560), riser(at(5, 590) - at(5, 560), 300, 9000), 0.26, wet=0.4)
fx.add(at(5, 588), whoosh(1.5, False, 100, 6000), 0.28, wet=0.55)                    # editorial reveal
fx.add(at(5, 592), impact(0.7), 0.30, wet=0.45)
fx.add(at(5, 598), sparkle(2.4, 70), 0.17, wet=0.8)
for f in (632, 650, 668):
    fx.add(at(5, f), blip(1568, 0.1), 0.05, pan=0.4, wet=0.8)
fx.add(at(5, 756), whoosh(1.0, True), 0.2, pan=(-0.6, 0.6), wet=0.4)
fx.add(at(5, 770), knock(130), 0.34, pan=0.0, wet=0.3)
fx.add(at(5, 782), knock(98), 0.42, pan=0.55, wet=0.3)
fx.add(at(5, 784), buzz(98, 0.6), 0.14, pan=0.55, wet=0.4)

# 6 · evidence
fx.add(at(6, 10), zip_light(), 0.2, pan=(-0.8, 0.8), wet=0.5)
for i in range(8):
    f = 40 + max(0, i - 0.15) / 7 * 140
    fx.add(at(6, f), word_tone(392 * 2 ** ((0, 2, 4, 7, 9, 12, 14, 16)[i] / 12)), 0.24, pan=-0.7 + 1.4 * i / 7, wet=0.55)
    fx.add(at(6, f), tick(1.3), 0.12, pan=-0.7 + 1.4 * i / 7, wet=0.3)
for i in range(6):
    fx.add(at(6, 90 + i * 12), blip(1760 + 110 * i, 0.025), 0.07, pan=-0.6 + 1.2 * i / 5, wet=0.4)
fx.add(at(6, 188), whoosh(1.6, True, 120, 6000), 0.26, wet=0.45)
for i in range(4):
    fx.add(at(6, 216 + i * 14), knock(92), 0.30, pan=-0.6 + 0.4 * i, wet=0.3)
    fx.add(at(6, 220 + i * 14), counting(), 0.12, pan=-0.6 + 0.4 * i, wet=0.35)
fx.add(at(6, 272), chirp(True), 0.1, wet=0.4)
fx.add(at(6, 322), counting(0.7), 0.15, pan=-0.4, wet=0.35)
fx.add(at(6, 340), chime(987.8), 0.14, pan=-0.3, wet=0.6)
fx.add(at(6, 342), sparkle(1.3), 0.12, wet=0.7)

# 7 · the future
for i in range(14):
    fx.add(at(7, 15 + i * 9), blip(hz(62 + (0, 2, 3, 7, 9)[i % 5] + 12 * (i // 5)), 0.08), 0.07, pan=-0.7 + 1.4 * i / 13, wet=0.75)
    fx.add(at(7, 15 + i * 9), tick(0.7), 0.1, pan=-0.7 + 1.4 * i / 13, wet=0.3)
fx.add(at(7, 40), riser(2.0, 150, 8000), 0.30, wet=0.5)
fx.add(at(7, 70), impact(0.7), 0.30, wet=0.5)
fx.add(at(7, 100), sparkle(2.6, 90), 0.2, wet=0.85)                                  # dawn, before the last notch
fx.add(at(7, 102), chime(880), 0.2, wet=0.85)
fx.add(at(7, 190), whoosh(0.8, False), 0.14, wet=0.6)
fx.add(at(7, 196), riser(0.6, 300, 8000), 0.24, wet=0.4)
fx.add(at(7, 214), impact(1.1), 0.56, wet=0.5)
fx.add(at(7, 292), whoosh(1.2, True, 100, 9000), 0.24, wet=0.55)
fx.add(at(7, 296), zip_light(), 0.14, pan=(-0.7, 0.0), wet=0.6)
fx.add(at(7, 298), zip_light(), 0.14, pan=(0.7, 0.0), wet=0.6)
fx.add(at(7, 300), impact(1.9), 0.66, wet=0.4)
fx.add(at(7, 336), latch(opening=True), 0.16, wet=0.8)
fx.add(at(7, 342), sparkle(2.2, 50), 0.13, wet=0.9)

# ───────────────────────── narration ─────────────────────────
voice = np.zeros(N)
for line in VOICE["lines"]:
    with wave.open(str(ROOT / "public/audio/voice" / f"{line['id']}.wav"), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec *= (1 / (1 + (75 / np.maximum(f, 1)) ** 4)) * (1 + 0.28 * np.exp(-((f - 3200) / 1800) ** 2))  # clean lows, lift presence
    x = np.fft.irfft(spec, len(x))
    x *= 10 ** (VOICE_DB / 20) / (np.sqrt(np.mean(x[np.abs(x) > 0.01] ** 2)) + 1e-9)
    knee = 0.32
    loud = np.abs(x) > knee
    x[loud] = np.sign(x[loud]) * (knee + 0.2 * np.tanh((np.abs(x[loud]) - knee) / 0.2))
    place(voice, x, line["globalStart"] / FPS)
room = reverb(np.stack([voice, voice]), 0.5, 0.11, 250, 5000)
voice_st = np.stack([voice, voice]) + room * 0.07

# ───────────────────────── mix ─────────────────────────
window = int(0.25 * SR)
presence = convolve((np.abs(voice) > 0.01).astype(float), np.ones(window) / window)[window // 2: window // 2 + N]
presence = np.clip(presence * 2.2, 0, 1)
smooth = np.hanning(int(0.4 * SR))
presence = np.clip(convolve(presence, smooth / smooth.sum())[len(smooth) // 2: len(smooth) // 2 + N], 0, 1)

time = np.arange(N) / SR
pump = np.ones(N)
dip = 1 - 0.28 * np.exp(-t_(0.45) / 0.14)
for t in kicks:
    i = int(t * SR)
    pump[i: i + len(dip)] = np.minimum(pump[i: i + len(dip)], dip[: N - i])

echoed = arps.x.copy()  # dotted-eighth ping-pong
for k in range(1, 6):
    d = int(0.6 * k * SR)
    src = arps.x[::-1] if k % 2 else arps.x
    echoed[:, d:] += src[:, :-d] * 0.46 ** k

tonal = (music.x + echoed) * pump + air.x
tonal += reverb((music.send + arps.send * 1.2 + air.send) * pump, 4.2, 1.15, 200, 6500) * 0.75
tonal += drums.x + reverb(drums.send, 1.2, 0.3) * 0.5

# opening darkness, the tape stop at the correction, silence until the new constraint lands
fade_in = np.clip((time - 5.5) / 5.0, 0, 1) ** 1.5
tonal *= fade_in
i0, span = int(ECLIPSE * SR), int(0.75 * SR)
rate = np.linspace(1, 0, span) ** 1.3
read = i0 + np.cumsum(rate)
slowed = np.stack([np.interp(read, np.arange(i0, i0 + span + 1), tonal[ch, i0: i0 + span + 1]) for ch in range(2)])
tonal[:, i0: i0 + span] = slowed * np.linspace(1, 0, span) ** 0.5
i1 = int((RELIGHT - 0.05) * SR)
tonal[:, i0 + span: i1] = 0
back = int(1.4 * SR)
tonal[:, i1: i1 + back] *= np.linspace(0, 1, back) ** 1.5

sounding = np.abs(tonal).max(axis=0) > 1e-3
tonal *= 10 ** (MUSIC_DB / 20) / (np.sqrt(np.mean(tonal[:, sounding] ** 2)) + 1e-12)
effects = (fx.x + reverb(fx.send, 2.6, 0.62, 220, 7000) * 0.6) * 0.62 * 10 ** (EFFECTS_DB / 20)

stems = {
    "music": tonal * (1 - 0.70 * presence),
    "effects": effects * (1 - 0.64 * presence),
    "voice": voice_st,
}
mix = sum(stems.values())
spec = np.fft.rfft(mix, axis=1)
spec *= 1 / (1 + (28 / np.maximum(np.fft.rfftfreq(N, 1 / SR), 1)) ** 6)  # remove sub-audible rumble
mix = np.fft.irfft(spec, N, axis=1)
fade = int(0.45 * SR)
for x in (mix, *stems.values()):
    x[:, -fade - int(0.15 * SR): -int(0.15 * SR)] *= np.linspace(1, 0, fade)
    x[:, -int(0.15 * SR):] = 0


def save(path, x):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x.T, -1, 1) * 32767).astype("<i2").tobytes())


OUT = ROOT / "public/audio/soundtrack.wav"


def loudness():
    r = subprocess.run(["npx", "remotion", "ffmpeg", "-hide_banner", "-i", str(OUT), "-af", "loudnorm=print_format=json", "-f", "null", "-"], cwd=ROOT, capture_output=True, text=True, check=True)
    return json.loads(re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r.stderr + r.stdout).group(0))


def limit(x, ceiling=0.84):
    knee = ceiling * 0.7
    over = np.abs(x) > knee
    y = x.copy()
    y[over] = np.sign(x[over]) * (knee + (ceiling - knee) * np.tanh((np.abs(x[over]) - knee) / (ceiling - knee)))
    return y


save(OUT, limit(mix))
gain = 1.0
for _ in range(3):  # converge on the target web-video loudness
    gain *= 10 ** ((TARGET_LUFS - float(loudness()["input_i"])) / 20)
    save(OUT, limit(mix * gain))
for name, x in stems.items():
    save(ROOT / "out/stems" / f"{name}.wav", x * gain)


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9)


print("act                      music  effects  voice   (average dBFS after mastering)")
for n_, a in enumerate(TL["acts"]):
    i, j = STARTS[n_] * SR // FPS, (STARTS[n_] + a["frames"]) * SR // FPS
    print(f"{a['name']:24s}" + "".join(f"{db(stems[k][:, i:j] * gain):8.1f}" for k in stems))
over = np.mean(np.abs(mix * gain) > 0.59) * 100
m = loudness()
print(f"effects placed: {fx.count} · samples into the limiter: {over:.2f}%")
print(f"soundtrack {N / SR:.2f}s · {m['input_i']} LUFS · true peak {m['input_tp']} dBTP · voice: {VOICE['engine']}")
