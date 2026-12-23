"""Gabarito para treinar a transcrição de bateria.

Gera faixas de bateria em que cada batida é conhecida (vários estilos, andamento que oscila, notas
fracas, viradas, pratos, sala), roda a transcrição do painel e mede o acerto:
- por batida (F1 com tolerância de 30 ms) para bumbo, caixa e chimbal/pratos;
- na grade final (o que o painel mostra): % de semicolcheias certas por peça.

Uso: .venv\\Scripts\\python.exe tools\\adt_eval.py [quantas faixas] [semente]
"""
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo as C  # noqa: E402

KITS = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "kits"
SR = C.SR

# estilos: padrões de 16 semicolcheias (k bumbo, s caixa, g caixa fraca, h chimbal, c prato no 1)
STYLES = {
    "rock": {"k": "x.......x.......", "s": "....x.......x...", "h": "x.x.x.x.x.x.x.x."},
    "rock2": {"k": "x.....x.x.......", "s": "....x.......x...", "h": "x.x.x.x.x.x.x.x."},
    "disco": {"k": "x...x...x...x...", "s": "....x.......x...", "h": "..x...x...x...x."},
    "funk": {"k": "x..x....x.x.....", "s": "....x..g.g..x...", "h": "xxxxxxxxxxxxxxxx"},
    "half": {"k": "x.........x.....", "s": "........x.......", "h": "x.x.x.x.x.x.x.x."},
    "punk": {"k": "x.x.x.x.x.x.x.x.", "s": "....x.......x...", "h": "x.x.x.x.x.x.x.x."},
    "pop16": {"k": "x.......x.x.....", "s": "....x.......x...", "h": "xxxxxxxxxxxxxxxx"},
    "ballad": {"k": "x.......x.......", "s": "....x.......x...", "h": "x...x...x...x..."},
    "shuffle": {"k": "x.......x.......", "s": "....x.......x...", "h": "x..xx..xx..xx..x"},
}
FILLS = [{"s": "........x.x.x.x."}, {"s": "............xxxx"}, {"s": "x.x.x.x.xxxxxxxx"}]


def load_kit(name):
    piece = {"k": 7, "s": 0, "h": 4, "c": 5}
    out = {}
    for key, n in piece.items():
        x, sr = sf.read(KITS / name / f"{n}.wav", dtype="float32")
        out[key] = x if x.ndim == 1 else x.mean(1)
    return out


def make_track(rng, bars=24):
    style = rng.choice(list(STYLES))
    kits = [d.name for d in KITS.iterdir() if (d / "0.wav").exists() and d.name not in ("808", "eletronica")]
    kit = load_kit(rng.choice(kits))
    bpm = rng.uniform(68, 172)
    drift = rng.uniform(0.01, 0.04)
    steps = bars * 16
    # tempo que oscila devagar (banda sem metrônomo)
    tempo = bpm * (1 + drift * np.sin(np.linspace(0, rng.uniform(2, 6), steps) + rng.uniform(0, 6)))
    step_t = np.concatenate([[0], np.cumsum(60 / tempo / 4)])[:-1] + 1.0
    dur = step_t[-1] + 3
    out = np.zeros(int(dur * SR) + SR, np.float32)
    truth = []          # (tempo em s, classe, compasso, passo)
    for b in range(bars):
        pat = dict(STYLES[style])
        if b % 8 == 7:
            f = FILLS[rng.integers(len(FILLS))]
            pat = {**pat, "s": "".join("x" if f["s"][i] == "x" or (i < 8 and pat["s"][i] in "xg") else "." for i in range(16)), "h": pat["h"][:8] + "." * 8}
        for key, row in pat.items():
            for s, ch in enumerate(row):
                if ch == ".":
                    continue
                i = b * 16 + s
                t = step_t[i] + rng.normal(0, 0.006)
                vel = 0.25 if ch == "g" else rng.uniform(0.6, 1.0)
                if key == "h" and s % 4:
                    vel *= 0.7
                smp = kit["s" if key in "sg" else key]
                n0 = int(t * SR)
                seg = smp[: len(out) - n0] * vel
                out[n0:n0 + len(seg)] += seg
                truth.append((t, "s" if key in "sg" else key, b, s, ch == "g"))
        if b % 8 == 0:
            n0 = int(step_t[b * 16] * SR)
            seg = kit["c"][: len(out) - n0] * 0.8
            out[n0:n0 + len(seg)] += seg
            truth.append((step_t[b * 16], "c", b, 0, False))
    # sala: um pouco de reverb e ruído de fundo (como a bateria separada pelo Demucs)
    ir = rng.normal(0, 1, int(0.35 * SR)) * np.exp(-np.linspace(0, 9, int(0.35 * SR)))
    rev = np.convolve(out, ir.astype(np.float32) * 0.015)[: len(out)]
    out = out + rev + rng.normal(0, 0.002, len(out)).astype(np.float32)
    out /= np.abs(out).max() + 1e-9
    return np.stack([out, out], 1), truth, step_t, style, bpm


CLS = {"k": "k", 0: "s", 4: "h", 5: "c"}


def f1(pred, true, tol=0.03):
    pred, true = sorted(pred), sorted(true)
    used = set()
    tp = 0
    for t in true:
        j = min(range(len(pred)), key=lambda k: abs(pred[k] - t), default=None) if pred else None
        if j is not None and abs(pred[j] - t) <= tol and j not in used:
            used.add(j); tp += 1
    p = tp / max(1, len(pred)); r = tp / max(1, len(true))
    return 2 * p * r / max(1e-9, p + r)


def evaluate(n=24, seed=1, transcribe=None, verbose=False):
    rng = np.random.default_rng(seed)
    tr = transcribe or C.transcribe
    scores = {"k": [], "s": [], "h": [], "grid": [], "tempo": []}
    for i in range(n):
        audio, truth, step_t, style, bpm = make_track(rng)
        hits, env = tr(audio)
        for c in ("k", "s", "h"):
            P = [t for t, pad, _ in hits if CLS.get(pad) == c or (c == "h" and CLS.get(pad) == "c")]
            T = [t for t, cc, *_ in truth if cc == c or (c == "h" and cc == "c")]
            scores[c].append(f1(P, T))
        # grade final, como o painel mostra
        b_est, _ = C.tempo(hits, env, None)
        beats = C.beat_track(env, b_est)
        beats, full, _ = C.to_bars_beats(hits, beats, len(audio) / SR)
        est_bpm = 60 / np.median(np.diff(beats))
        ratio = est_bpm / bpm
        scores["tempo"].append(min(abs(ratio - 1), abs(ratio - 2), abs(ratio - 0.5)) < 0.04)
        # posição absoluta de cada nota pela grade estimada x verdade, peça por peça
        def grid_times(rows):
            out = []
            for bi, row in enumerate(rows):
                for key, pat in row.items():
                    c = CLS.get(int(key) if key != "k" else "k")
                    for s, ch in enumerate(pat):
                        if ch == "x":
                            pos = bi * 4 + s / 4
                            j = int(pos)
                            if j + 1 < len(beats):
                                out.append((beats[j] + (pos - j) * (beats[j + 1] - beats[j]), "h" if c == "c" else c))
            return out
        G = grid_times(full)
        g = [f1([t for t, c in G if c == cc], [t for t, c2, *_ in truth if (c2 == cc or (cc == "h" and c2 == "c"))], 0.05) for cc in ("k", "s", "h")]
        scores["grid"].append(np.mean(g))
        for cc, v in zip(("gk", "gs", "gh"), g):
            scores.setdefault(cc, []).append(v)
        if verbose:
            print(f"{i:2d} {style:8s} {bpm:5.1f}bpm  k={scores['k'][-1]:.2f} s={scores['s'][-1]:.2f} h={scores['h'][-1]:.2f}  grade={scores['grid'][-1]:.2f} (k {g[0]:.2f} s {g[1]:.2f} h {g[2]:.2f}) tempo={'ok' if scores['tempo'][-1] else 'ERRO'} ({est_bpm:.1f})")
    return {k: float(np.mean(v)) for k, v in scores.items()}


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 24
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    r = evaluate(n, seed, verbose=True)
    print("MÉDIA", {k: round(v, 3) for k, v in r.items()})
