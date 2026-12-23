"""Gera uma música de teste (sem direitos autorais) para validar a separação e a transcrição da bateria.

Bateria (bumbo no 1 e no 3, caixa no 2 e no 4, chimbal em colcheias, crash no começo de cada 8 compassos),
baixo, acordes e uma melodia, a 120 BPM, com 1,25 s de silêncio antes do primeiro tempo.
Grava capturas/musica_teste.mp3 e capturas/musica_teste.json (o gabarito: andamento, início e notas da bateria).
Uso: .venv\\Scripts\\python.exe tools\\musica_teste.py
"""
import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
BPM = 120
LEAD = 1.25          # segundos antes do primeiro tempo
BARS = 24
OUT = Path(__file__).resolve().parent.parent / "capturas"
rng = np.random.default_rng(7)


def env(n, decay):
    return np.exp(-np.arange(n) / (SR * decay))


def kick():
    n = int(SR * 0.35)
    t = np.arange(n) / SR
    f = 50 + 90 * np.exp(-t / 0.03)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.12)


def snare():
    n = int(SR * 0.25)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    noise = noise - np.concatenate(([0], noise[:-1]))
    return 0.55 * noise * env(n, 0.07) + 0.5 * np.sin(2 * np.pi * 190 * t) * env(n, 0.05)


def hat():
    n = int(SR * 0.05)
    x = rng.standard_normal(n)
    for _ in range(3):
        x = x - np.concatenate(([0], x[:-1]))
    return 0.12 * x / np.max(np.abs(x)) * env(n, 0.012)


def crash():
    n = int(SR * 1.4)
    x = rng.standard_normal(n)
    x = x - np.concatenate(([0], x[:-1]))
    return 0.3 * x / np.max(np.abs(x)) * env(n, 0.45)


def tone(freq, dur, kind="saw", decay=0.6):
    n = int(SR * dur)
    t = np.arange(n) / SR
    if kind == "saw":
        x = 2 * ((t * freq) % 1) - 1
    elif kind == "tri":
        x = 2 * np.abs(2 * ((t * freq) % 1) - 1) - 1
    else:
        x = np.sin(2 * np.pi * freq * t)
    fade = np.minimum(1, (n - np.arange(n)) / (SR * 0.02))
    return x * env(n, decay) * fade


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def main():
    beat = 60 / BPM
    total = int(SR * (LEAD + BARS * 4 * beat + 2))
    drums = np.zeros(total)
    music = np.zeros(total)
    truth = []

    def add(buf, x, t, gain=1.0):
        i = int(t * SR)
        j = min(len(buf), i + len(x))
        buf[i:j] += gain * x[: j - i]

    prog = [57, 53, 48, 55]   # Lá, Fá, Dó, Sol
    for b in range(BARS):
        t0 = LEAD + b * 4 * beat
        root = prog[b % 4]
        for s in range(16):
            ts = t0 + s * beat / 4
            if s in (0, 8):
                add(drums, kick(), ts, 0.9)
                truth.append([b, s, "k"])
            if s in (4, 12):
                add(drums, snare(), ts, 0.7)
                truth.append([b, s, "0"])
            if s % 2 == 0:
                add(drums, hat(), ts, 0.8 if s % 4 == 0 else 0.55)
                truth.append([b, s, "4"])
        if b % 8 == 0:
            add(drums, crash(), t0, 0.8)
            truth.append([b, 0, "5"])
        for s in range(0, 16, 2):           # baixo em colcheias
            add(music, tone(hz(root - 24), beat / 2 * 0.9, "saw", 0.3) * 0.25, t0 + s * beat / 4)
        third = 3 if root in (57,) else 4
        for m in (root, root + third, root + 7):   # acorde segurado
            add(music, tone(hz(m), 4 * beat, "tri", 1.5) * 0.08, t0)
        for k in range(4):                  # melodia simples
            add(music, tone(hz(root + 12 + [0, 4, 7, 12][(b + k) % 4]), beat * 0.9, "sine", 0.4) * 0.12, t0 + k * beat)

    mix = 0.6 * drums + music
    mix = mix / np.max(np.abs(mix)) * 0.9
    stereo = np.column_stack([mix, mix])
    OUT.mkdir(exist_ok=True)
    wav = OUT / "musica_teste.wav"
    sf.write(wav, stereo, SR)
    mp3 = OUT / "musica_teste.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-b:a", "192k", str(mp3)], check=True)
    wav.unlink()
    (OUT / "musica_teste.json").write_text(json.dumps({"bpm": BPM, "offset": LEAD, "bars": BARS, "notes": truth}), encoding="utf-8")
    print(f"ok: {mp3} ({BARS} compassos a {BPM} BPM, primeiro tempo em {LEAD} s)")


if __name__ == "__main__":
    main()
