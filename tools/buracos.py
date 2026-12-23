"""Buracos da pista: compasso em que o baterista toca (golpes na faixa da bateria) mas a pista quase não tem nota,
porque o detector não ouviu. Aqui sai a lista dos golpes desses compassos, já com a peça provável por faixa de
frequência (grave = bumbo, médio = caixa, agudo = chimbal). O painel usa quando não há compasso vizinho parecido
para copiar (gapFix em painel/index.html).

Uso: .venv\\Scripts\\python.exe tools\\buracos.py          (todas as suas músicas)
     .venv\\Scripts\\python.exe tools\\buracos.py <id> ...  (só essas)
"""
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SUAS = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "suas"
SR = 22050
BANDS = {"low": [("lowpass", 110)], "mid": [("highpass", 150), ("lowpass", 1200)], "high": [("highpass", 6500)]}


def band_onsets(y):
    """Golpes por faixa: subida da energia (log) acima do limiar local, e perto do volume da bateria."""
    out = {}
    for name, filt in BANDS.items():
        x = y
        for kind, f in filt:
            x = sosfilt(butter(2, f, btype=kind, fs=SR, output="sos"), x)
        hop, win = 220, 441
        n = (len(x) - win) // hop
        idx = np.arange(n)[:, None] * hop + np.arange(0, win, 2)[None, :]
        e = np.log(1e-9 + (x[idx] ** 2).sum(axis=1))
        top = np.quantile(e, 0.98)
        d = np.zeros(n)
        d[2:] = np.maximum(0, e[2:] - e[:-2])
        peaks = []
        for i in range(3, n - 2):
            if d[i] < d[i - 1] or d[i] < d[i + 1] or d[i] < 0.5:
                continue
            if max(e[i], e[i + 1], e[i + 2]) < top - 4.5:
                continue
            w = d[max(0, i - 70):i + 70]
            m = np.median(w)
            mad = np.median(np.abs(w - m))
            t = i * hop / SR + 0.01
            if d[i] > m + 2.5 * mad + 0.8 and (not peaks or t - peaks[-1] > 0.05):
                peaks.append(t)
        out[name] = np.array(peaks)
    return out


def load_onsets(s):
    y, sr = sf.read(SUAS / s["id"] / "bateria.ogg", dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    if sr != SR:
        import librosa
        y = librosa.resample(y, orig_sr=sr, target_sr=SR)
    return band_onsets(y)


def hats_for(s, on):
    """Chimbal que o detector não ouviu: compasso sem chimbal/ride/prato na pista, mas com uma fila de golpes
    agudos na gravação (6 ou mais semicolcheias diferentes, fora das notas de caixa e prato). Esses golpes
    viram chimbal fechado."""
    beats = np.array(s["beats"])
    hi_all = on["high"]
    by_key = {}
    for t, k, *_ in s.get("timesFull", []):
        by_key.setdefault(k, []).append(t)
    other = np.array(sorted(by_key.get("0", []) + by_key.get("5", []) + by_key.get("6", []) + by_key.get("1", []) + by_key.get("2", [])))
    out = []
    for b, row in enumerate(s["full"]):
        if b * 4 + 4 >= len(beats):
            break
        tk = sum(row.get(k, "").count("x") for k in ("4", "6"))
        if tk >= 4:
            continue
        a, z = beats[b * 4], beats[b * 4 + 4]
        hi = hi_all[(hi_all >= a - 0.03) & (hi_all < z - 0.03)]
        if len(other):
            hi = np.array([t for t in hi if np.min(np.abs(other - t)) > 0.035])
        steps = set()
        for t in hi:
            i = min(int(np.searchsorted(beats, t, side="right")) - 1, len(beats) - 2)
            st = (i - b * 4) * 4 + int(round((t - beats[i]) / ((beats[i + 1] - beats[i]) / 4)))
            if 0 <= st < 16:
                steps.add(st)
        if len(steps) >= 6 and sum(1 for st in steps if st % 2 == 0) >= 4 and tk < 0.5 * len(steps):
            out += [round(float(t), 3) for t in hi]
    return out


def holes_for(s, on=None):
    on = on or load_onsets(s)
    beats = np.array(s["beats"])
    full = s["full"]
    cnt = [sum(p.count("x") for p in row.values()) for row in full]
    per = []
    for b in range(len(full)):
        if b * 4 + 4 >= len(beats):
            break
        a, z = beats[b * 4], beats[b * 4 + 4]
        lo = on["low"][(on["low"] >= a) & (on["low"] < z)]
        mi = on["mid"][(on["mid"] >= a) & (on["mid"] < z)]
        hi = on["high"][(on["high"] >= a) & (on["high"] < z)]
        hits = len(set(np.round(np.concatenate([lo, mi, hi]) / 0.04).astype(int)))
        per.append((b, lo, mi, hi, hits))
    # quantas notas a pista costuma ter por golpe da faixa, nesta música
    rs = sorted(cnt[b] / h for b, *_, h in per if h >= 4)
    r = rs[len(rs) // 2] if rs else 0
    out = []
    for b, lo, mi, hi, hits in per:
        empty = cnt[b] == 0 and hits >= 3          # compasso sem nenhuma nota com golpes claros (pancadas da introdução)
        if not empty and (hits < 5 or cnt[b] >= 0.35 * r * hits):
            continue
        near = lambda arr, t, tol=0.03: len(arr) and np.min(np.abs(arr - t)) <= tol
        for t in lo:
            out.append([round(float(t), 3), "k"])
        for t in mi:
            if not near(lo, t):
                out.append([round(float(t), 3), "0"])
        for t in hi:
            out.append([round(float(t), 3), "4"])
    return sorted(out)


def main():
    lib_p = SUAS / "suas.json"
    lib = json.loads(lib_p.read_text(encoding="utf-8"))
    only = set(sys.argv[1:])
    for s in lib:
        if only and s["id"] not in only:
            continue
        if not (SUAS / s["id"] / "bateria.ogg").exists():
            continue
        on = load_onsets(s)
        s["holes"] = holes_for(s, on)
        s["hats"] = hats_for(s, on)
        print(s["id"], len(s["holes"]), "golpes em buracos,", len(s["hats"]), "de chimbal", flush=True)
    lib_p.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
