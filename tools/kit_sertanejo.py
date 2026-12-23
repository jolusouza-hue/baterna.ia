"""Cria o kit "Sertanejo (palco)" a partir dos kits Rock (Power) e Acústica já extraídos por tools/baixar_kits.py.

Som de sertanejo de DVD/arena: bumbo seco com estalo, caixa brilhante com eco de palco, tons com ataque,
chimbal e pratos limpos. Só equalização, compressão leve e um eco sintético (nada baixado).
Uso: .venv\\Scripts\\python.exe tools\\kit_sertanejo.py
"""
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, lfilter, sosfilt

KITS = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "kits"
OUT = KITS / "sertanejo"
SR = 44100
MAX_SECONDS = 4.0


def load(kit, piece):
    x, sr = sf.read(KITS / kit / f"{piece}.wav", dtype="float64")
    assert sr == SR
    return x if x.ndim == 1 else x.mean(axis=1)


def biquad(y, kind, f, gain_db, q=0.9):
    """Filtros RBJ: peak (sino), low/high (prateleira)."""
    a, w = 10 ** (gain_db / 40), 2 * np.pi * f / SR
    cw, sw = np.cos(w), np.sin(w)
    al = sw / (2 * q)
    if kind == "peak":
        b = [1 + al * a, -2 * cw, 1 - al * a]
        d = [1 + al / a, -2 * cw, 1 - al / a]
    else:
        s = 2 * np.sqrt(a) * al
        sg = 1 if kind == "high" else -1
        b = [a * ((a + 1) + sg * (a - 1) * cw + s), -2 * sg * a * ((a - 1) + sg * (a + 1) * cw), a * ((a + 1) + sg * (a - 1) * cw - s)]
        d = [(a + 1) - sg * (a - 1) * cw + s, 2 * sg * ((a - 1) - sg * (a + 1) * cw), (a + 1) - sg * (a - 1) * cw - s]
    return lfilter(np.array(b) / d[0], np.array(d) / d[0], y)


def hp(y, f):
    return sosfilt(butter(2, f, "highpass", fs=SR, output="sos"), y)


def squash(y, drive):
    """Compressão leve (saturação suave): mais pegada sem mudar o pico."""
    p = np.max(np.abs(y)) or 1
    return np.tanh(drive * y / p) / np.tanh(drive) * p


def decay(y, after, tau):
    """Encurta a cauda: depois de 'after' segundos o som cai com constante 'tau'."""
    t = np.arange(len(y)) / SR
    return y * np.where(t < after, 1, np.exp(-(t - after) / tau))


rng = np.random.default_rng(7)
_n = int(SR * 1.6)
_t = np.arange(_n) / SR
IR = rng.standard_normal(_n) * np.exp(-_t / 0.32)          # cauda de ~1 s (RT60)
IR = sosfilt(butter(2, [250, 7000], "bandpass", fs=SR, output="sos"), IR)
IR[: int(SR * 0.018)] = 0                                   # pré-atraso de palco
IR /= np.sqrt(np.sum(IR ** 2))


def room(y, wet):
    tail = fftconvolve(np.concatenate([y, np.zeros(len(IR))]), IR)[: len(y) + len(IR)]
    dry = np.concatenate([y, np.zeros(len(IR))])
    tail *= (np.max(np.abs(y)) or 1) / (np.max(np.abs(tail)) or 1)
    return dry + wet * tail


def kick():
    y = hp(load("rock", 7), 35)
    y = biquad(y, "peak", 62, 3)
    y = biquad(y, "peak", 380, -5, 1.2)
    y = biquad(y, "peak", 3600, 7, 1.0)
    y = decay(squash(y, 1.8), 0.035, 0.16)
    return room(y, 0.05)


def snare():
    y = hp(load("rock", 0), 110)
    y = biquad(y, "peak", 210, 2.5)
    y = biquad(y, "peak", 900, -2, 1.2)
    y = biquad(y, "high", 5200, 5)
    return room(squash(y, 1.5), 0.38)


def tom(piece):
    y = hp(load("rock", piece), 60)
    y = biquad(y, "peak", 420, -4, 1.1)
    y = biquad(y, "peak", 4200, 4, 1.0)
    return room(squash(decay(y, 0.12, 0.45), 1.3), 0.25)


def metal(piece, wet, cut=380):
    y = hp(load("acustica", piece), cut)
    y = biquad(y, "high", 8500, 3)
    return room(y, wet)


PIECES = {
    "7": kick, "0": snare, "1": lambda: tom(1), "2": lambda: tom(2), "3": lambda: tom(3),
    "4": lambda: metal(4, 0.08), "hh_open": lambda: metal("hh_open", 0.12), "hh_pedal": lambda: metal("hh_pedal", 0.06),
    "5": lambda: metal(5, 0.22, 200), "6": lambda: metal(6, 0.12, 200),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for piece, make in PIECES.items():
        y = make()[: int(SR * MAX_SECONDS)]
        nz = np.nonzero(np.abs(y) > 1e-4 * np.max(np.abs(y)))[0]   # corta o silêncio do fim
        y = y[: nz[-1] + 1] if len(nz) else y
        k = min(len(y), int(SR * 0.01))
        y[-k:] *= np.linspace(1, 0, k)
        y = y / (np.max(np.abs(y)) or 1) * 0.95
        sf.write(OUT / f"{piece}.wav", y.astype(np.float32), SR, subtype="PCM_16")
        print(f"  {piece}: {len(y) / SR:.2f}s", flush=True)
    print("kit sertanejo ok")


if __name__ == "__main__":
    main()
