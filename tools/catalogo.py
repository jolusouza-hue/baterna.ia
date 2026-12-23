"""Catálogo de músicas reais para treinar (licença Creative Commons BY 4.0, Kevin MacLeod / incompetech.com).

Para cada música:
1. baixa o MP3 (painel/sounds/catalogo/src);
2. separa a bateria com o Demucs (htdemucs): fica "banda sem bateria" e "só a bateria";
3. ouve a bateria separada e tira as notas: andamento, primeiro tempo do compasso, bumbo, caixa,
   chimbal e prato, encaixadas na grade de semicolcheias;
4. grava painel/sounds/catalogo/<id>/{banda.ogg, bateria.ogg} e painel/sounds/catalogo/catalogo.json.

Uso: .venv\\Scripts\\python.exe tools\\catalogo.py [id ...]   (sem id: todas; já processadas são puladas)
"""
import json
import struct
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

OUT = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "catalogo"
SR = 44100
BASE = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
ARTIST = "Kevin MacLeod"
LICENSE = "CC BY 4.0"

# id, título no site, estilo
SONGS = [
    ("sock-hop", "Sock Hop", "Rock and roll"),
    ("cool-rock", "Cool Rock", "Rock"),
    ("happy-alley", "Happy Alley", "Rock"),
    ("big-rock", "Big Rock", "Rock"),
    ("gearhead", "Gearhead", "Rock"),
    ("porch-blues", "Porch Blues", "Blues"),
    ("slow-burn", "Slow Burn", "Blues"),
    ("gonna-start", "Gonna Start", "Reggae"),
    ("beach-party", "Beach Party", "Reggae"),
    ("funky-one", "Funky One", "Funk"),
    ("protofunk", "Protofunk", "Funk"),
    ("stylefunk", "StyleFunk", "Funk"),
    ("club-seamus", "Club Seamus", "Disco"),
    ("disco-con-tutti", "Disco con Tutti", "Disco"),
    ("bossabossa", "BossaBossa", "Bossa nova"),
]

HOP = 441          # 10 ms por quadro
FPS = SR / HOP
BEAT_TIGHT = 120.0                # quanto a grade resiste a mudar de andamento (nas gravações reais, firme acerta mais: 120)


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def download(title, dest):
    if dest.exists() and dest.stat().st_size > 100000:
        return
    url = BASE + urllib.parse.quote(title) + ".mp3"
    log("baixando", url)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Badrums)"})
    with urllib.request.urlopen(req, timeout=120) as r:
        dest.write_bytes(r.read())


def id3_bpm(path):
    """Andamento gravado na etiqueta ID3 (TBPM), quando existe."""
    data = path.read_bytes()[:200000]
    if data[:3] != b"ID3":
        return None
    size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
    pos = 10
    while pos + 10 < min(size + 10, len(data)):
        fid = data[pos:pos + 4]
        fsize = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        if not fid.strip(b"\x00") or fsize <= 0:
            break
        if fid == b"TBPM":
            txt = data[pos + 11:pos + 10 + fsize].decode("latin1", "ignore").strip("\x00 ")
            try:
                return float(txt)
            except ValueError:
                return None
        pos += 10 + fsize
    return None


def separate(path):
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    torch.set_num_threads(12)
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    wav = torch.from_numpy(x.T.copy())
    if sr != SR:
        import torchaudio
        wav = torchaudio.functional.resample(wav, sr, SR)
    if wav.shape[0] == 1:
        wav = wav.repeat(2, 1)
    model = get_model("htdemucs")
    model.eval()
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        out = apply_model(model, ((wav - mean) / std)[None], device="cpu", shifts=0, split=True, overlap=0.25, progress=False)[0]
    out = out * std + mean
    names = list(model.sources)
    drums = out[names.index("drums")].numpy().T
    band = sum(out[i] for i, n in enumerate(names) if n != "drums").numpy().T
    return band, drums


# ---------- transcrição da bateria ----------
BANDS = {"k": (35, 120), "s": (180, 900), "n": (1800, 5000), "h": (7000, 15500)}


def band_energy(x):
    n = 2048
    win = np.hanning(n).astype(np.float32)
    nfr = 1 + (len(x) - n) // HOP
    freqs = np.fft.rfftfreq(n, 1 / SR)
    masks = {b: (freqs >= lo) & (freqs < hi) for b, (lo, hi) in BANDS.items()}
    out = {b: np.zeros(nfr, np.float32) for b in BANDS}
    for start in range(0, nfr, 1500):
        idx = np.arange(start, min(nfr, start + 1500))
        frames = np.stack([x[i * HOP:i * HOP + n] for i in idx]) * win
        spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
        for b, m in masks.items():
            out[b][idx] = spec[:, m].sum(1)
    return out


def onset_fn(e):
    ref = np.percentile(e, 60) + 1e-9
    le = np.log1p(e / ref * 4)
    o = np.maximum(0, np.diff(le, prepend=le[0]))
    return np.convolve(o, [0.25, 0.5, 0.25], "same")


def local_std(o, sec=3.0):
    """Desvio do sinal em volta de cada ponto (~3 s): o quanto aquele trecho costuma variar."""
    w = int(FPS * sec)
    m = np.convolve(o, np.ones(w) / w, "same")
    m2 = np.convolve(o * o, np.ones(w) / w, "same")
    return np.sqrt(np.maximum(m2 - m * m, 1e-12))


def pick(o, k, min_gap=0.055, local=False):
    w = int(FPS * 0.6)
    mov = np.convolve(o, np.ones(w) / w, "same")
    # local: num trecho com prato soando direto, as batidas por cima se destacam menos do que na
    # música inteira; o limiar acompanha o trecho (sem cair abaixo da metade do geral)
    spread = np.maximum(local_std(o), 0.5 * o.std()) if local else o.std()
    thr = mov + k * spread
    cand = np.where((o > thr) & (o >= np.roll(o, 1)) & (o >= np.roll(o, -1)))[0]
    keep = []
    for i in cand:
        if keep and (i - keep[-1]) / FPS < min_gap:
            if o[i] > o[keep[-1]]:
                keep[-1] = i
            continue
        keep.append(i)
    return np.array(keep, int)


def transcribe(drums):
    x = drums.mean(1).astype(np.float32)
    E = band_energy(x)
    O = {b: onset_fn(e) for b, e in E.items()}
    L = {b: np.log10(e + 1e-9) for b, e in E.items()}
    Z = {b: o / (o.std() + 1e-9) for b, o in O.items()}
    # candidatos: qualquer ataque em qualquer faixa, juntando os que caem a menos de 30 ms
    cand = sorted(set(pick(O["k"], 1.4)) | set(pick(O["s"] + O["n"], 1.4)) | set(pick(O["h"], 0.9, local=HAT_LOCAL)))
    if HAT_LOCAL:   # o "quanto se destacou" do chimbal também é medido no trecho
        Z["h"] = O["h"] / np.maximum(local_std(O["h"]), 0.5 * O["h"].std())
    merged = []
    for i in cand:
        if merged and i - merged[-1] <= 3:
            continue
        merged.append(i)
    feat = []
    for i in merged:
        w = slice(i, i + 4)
        z = slice(max(0, i - 2), i + 4)
        feat.append((i, L["k"][w].max(), L["s"][w].max(), L["n"][w].max(), L["h"][w].max(),
                     Z["k"][z].max(), max(Z["s"][z].max(), Z["n"][z].max()), Z["h"][z].max()))
    if not feat:
        return [], sum(Z.values())
    F = np.array(feat)
    pk, ps, ph = (np.percentile(F[:, c], 92) for c in (1, 2, 4))
    hE = E["h"]
    hits = []
    # a decisão é pela energia de cada faixa no ataque: a caixa enche o meio (180-900 Hz) e o ruído
    # da esteira; o bumbo tem o grave muito acima do meio; o chimbal só aparece no agudo
    for i, lk, ls, ln, lh, zk, zs, zh in feat:
        t = i / FPS
        snare = ls >= ps - 0.55 and zs >= 1.2
        kick = lk >= pk - 0.65 and (lk - ls) >= 0.8 and zk >= 1.2
        # bumbo encorpado (muito médio junto): o ataque do grave bem destacado já basta, se não é caixa
        if not kick and not snare and KICK_FAT and lk >= pk - 0.4 and (lk - ls) >= 0.4 and zk >= 3:
            kick = True
        if kick:
            hits.append((t, "k", float(zk)))
        if snare:
            hits.append((t, 0, float(zs)))
        if not snare and zh >= 1.0 and lh >= ph - 1.3:
            later = hE[min(len(hE) - 1, i + int(0.35 * FPS))]
            crash = lh >= ph - 0.2 and later > 0.45 * hE[i] and zh >= 3
            hits.append((t, 5 if crash else 4, float(zh)))
    hits.sort(key=lambda h: h[0])
    # chimbal aberto: depois do ataque o agudo continua soando (fechado morre logo). Mede ~120 ms depois
    # (ou antes, se o próximo chimbal vier logo), descontando o chiado de fundo dos pratos
    ht = [t for t, p, _ in hits if p == 4]
    crashes = [t for t, p, _ in hits if p == 5]
    opens = set()
    for k, t in enumerate(ht):
        i = int(t * FPS)
        if i < 4:
            continue
        gap = ht[k + 1] - t if k + 1 < len(ht) else 1.0
        d = int(min(0.12, 0.6 * gap) * FPS)
        if d < 5 or i + d >= len(hE):
            continue
        pk, base = hE[i:i + 3].max(), hE[i - 4:i - 1].min()
        # junto de um prato de ataque, o "soar" é do prato, não do chimbal
        if any(abs(tc - t) < 0.06 for tc in crashes):
            continue
        # crash/ride soam muito mais que chimbal aberto (0,3 a 1 s): se 350 ms depois ainda está alto, é prato
        far = hE[min(len(hE) - 1, i + int(0.35 * FPS))]
        if (far - base) / (pk - base + 1e-12) > 0.45:
            continue
        if (hE[i + d] - base) / (pk - base + 1e-12) > OPEN_HH:
            opens.add(round(float(t), 3))
    transcribe.open_times = opens
    env = sum(o / (o.std() + 1e-9) for o in O.values())
    return hits, env


KICK_FAT = True          # aceita bumbo com muito médio quando o ataque do grave é forte
# o detector marca a batida ~28 ms ANTES do ataque: as janelas de energia são centradas e "enxergam" a
# batida antes dela começar (medido com batidas sintéticas em instantes conhecidos: bumbo -29 ms, caixa
# -28 ms). As notas finais andam esse tanto para a frente e caem no instante em que o som começa.
ONSET_LAG = 0.028
HAT_LOCAL = True         # limiar do chimbal/pratos pelo trecho (acha batidas em cima de prato soando direto)
OPEN_HH = 0.5            # quanto do ataque o chimbal ainda soa depois de ~120 ms para contar como aberto
OPEN_VOTE = 0.6          # fração das repetições de uma posição do compasso que precisa abrir para valer aberto


# ---------- transcrição por timbre (NMF semi-adaptativa) ----------
# O espectro da bateria é explicado como soma de "moldes" (bumbo, caixa, chimbal, outro) vezes a força
# de cada um no tempo. Os moldes começam com o som de batidas claras da própria gravação e se ajustam;
# a força de cada molde vira a pista de ataques daquela peça, mesmo quando duas tocam juntas.
NMF_FFT = 1024
NMF_HOP = 220                     # 5 ms
NMF_FPS = SR / NMF_HOP
NMF_LAG = -0.012                  # o ataque detectado sai ~12 ms adiantado (medido no gabarito)
# por peça: (subida mínima da força, força mínima logo depois), relativas às batidas fortes; ajustado pelo gabarito
NMF_THR = {"k": (0.5, 0.6), 0: (0.35, 0.5), 4: (0.2, 0.3)}
NMF_SNARE_COINC = 0.88
NMF_SNARE_NOISE = 9.0            # o chiado não separou caixa de chimbal no gabarito: fica desligado


def log_spec(x, nb=80):
    win = np.hanning(NMF_FFT).astype(np.float32)
    nfr = 1 + (len(x) - NMF_FFT) // NMF_HOP
    freqs = np.fft.rfftfreq(NMF_FFT, 1 / SR)
    edges = np.geomspace(30, 16000, nb + 1)
    idx = np.clip(np.searchsorted(edges, freqs) - 1, -1, nb)
    S = np.zeros((nb, nfr), np.float32)
    for start in range(0, nfr, 4000):
        ii = np.arange(start, min(nfr, start + 4000))
        frames = np.stack([x[i * NMF_HOP:i * NMF_HOP + NMF_FFT] for i in ii]) * win
        mag = np.abs(np.fft.rfft(frames, axis=1)).T
        for b in range(nb):
            m = idx == b
            if m.any():
                S[b, ii] = mag[m].mean(0)
    return S, edges


def default_template(edges, lo, hi):
    c = np.sqrt(edges[:-1] * edges[1:])
    w = np.exp(-0.5 * ((np.log(c) - np.log(np.sqrt(lo * hi))) / (0.5 * np.log(hi / lo) + 1e-9)) ** 2)
    return w / (w.sum() + 1e-9)


def transcribe_nmf(drums, iters=80):
    x = drums.mean(1).astype(np.float32) if drums.ndim > 1 else drums.astype(np.float32)
    S, edges = log_spec(x)
    S = S ** 0.6                                    # compressão: sons fracos (notas fantasmas) aparecem
    nb, T = S.shape
    # moldes iniciais: batidas claras da própria gravação (pelo detector de faixas), ou formas padrão
    hits0, _ = transcribe(np.stack([x, x], 1))
    W0 = []
    for cls, (lo, hi) in (("k", (40, 120)), (0, (200, 5000)), (4, (6000, 15000))):
        others = [t for t, p, _ in hits0 if p != cls]
        frames = []
        for t, p, _ in hits0:
            if p != cls or (others and min(abs(o - t) for o in others) < 0.04):
                continue
            i = int(t * NMF_FPS)
            if i + 6 < T:
                frames.append(S[:, i:i + 6].mean(1))
        tpl = np.mean(frames, 0) if len(frames) >= 4 else default_template(edges, lo, hi)
        W0.append(tpl / (tpl.sum() + 1e-9))
    W0.append(default_template(edges, 300, 3000))   # "outro": tons, pratos, vazamento
    W = np.stack(W0, 1).astype(np.float32)
    Wfix = W.copy()
    H = np.maximum(W.T @ S, 1e-6)
    eps = 1e-9
    for it in range(iters):
        H *= (W.T @ S) / (W.T @ (W @ H) + eps)
        if it < iters // 2:                         # moldes se ajustam no começo, mas sem perder a identidade
            Wn = W * ((S @ H.T) / ((W @ H) @ H.T + eps))
            Wn /= Wn.sum(0, keepdims=True) + eps
            a = 0.5 * (1 - it / (iters // 2))
            W = (1 - a) * Wfix + a * Wn
            W /= W.sum(0, keepdims=True) + eps
    hits = []
    envs = []
    names = ["k", 0, 4]
    for c, name in enumerate(names):
        h = np.convolve(H[c], [0.25, 0.5, 0.25], "same")
        # referência local: o mais forte desta peça nos ~3 s em volta (intro e verso suaves também contam),
        # mas nunca abaixo de 30% do forte da música inteira (silêncio não vira batida)
        win = int(NMF_FPS * 1.5)
        pad_h = np.pad(h, win, mode="edge")
        local = np.lib.stride_tricks.sliding_window_view(pad_h, 2 * win + 1).max(1)[: len(h)]
        # (no gabarito, a referência local ajudou o chimbal e piorou o bumbo: só o chimbal usa)
        ref = (np.maximum(local, 0.3 * np.percentile(h, 97)) if name == 4 else np.percentile(h, 97)) + 1e-9
        # subida da força em escala linear (relativa às batidas fortes): o vazamento de outra peça
        # mexe pouco na força deste molde, então não passa do limiar
        o = np.maximum(0, h - np.roll(h, 2)) / ref
        envs.append(o / (o.std() + 1e-9))
        rise, floor = NMF_THR[name]
        level_after = np.array([h[i:i + 8].max() if i + 8 <= T else h[i] for i in range(T)]) / ref
        gap = int(NMF_FPS * (0.07 if name != 4 else 0.05))
        cand = np.where((o > rise) & (o >= np.roll(o, 1)) & (o >= np.roll(o, -1)) & (level_after > floor))[0]
        keep = []
        for i in cand:
            if keep and i - keep[-1] < gap:
                if o[i] > o[keep[-1]]:
                    keep[-1] = i
                continue
            keep.append(i)
        # força: quanto a peça soou logo depois do ataque (para separar notas fracas)
        level = np.log1p(H[c] / (np.percentile(H[c], 95) + 1e-9))
        for i in keep:
            strength = float(level[i:i + 6].max()) if i + 6 <= T else float(level[i])
            t = i / NMF_FPS - NMF_LAG
            pad = name
            if name == 4:
                # prato de ataque: o agudo continua soando por mais de 300 ms
                later = H[c][min(T - 1, i + int(0.35 * NMF_FPS))]
                if later > 0.5 * H[c][i:i + 6].max() and strength > 0.6:
                    pad = 5
            hits.append((t, pad, strength))
    hits.sort(key=lambda h: h[0])
    # caixa junto com bumbo ou chimbal: o molde da caixa acende um pouco com o vazamento deles;
    # nesses pontos a caixa só vale se for forte (caixa sozinha, mesmo fraca, continua valendo)
    # ...ou se a esteira da caixa (o chiado de 1,5 a 5 kHz) subiu de verdade naquele instante
    nb_ = (edges[:-1] >= 1500) & (edges[1:] <= 5200)
    noise = S[nb_].sum(0)
    nref = np.percentile(noise, 97) + 1e-9
    def snare_noise(t):
        i = int((t + NMF_LAG) * NMF_FPS)
        if i < 6 or i + 6 > T:
            return 0.0
        return float((noise[i:i + 5].max() - noise[i - 6:i - 1].mean()) / nref)
    others = np.array([t for t, p, _ in hits if p in ("k", 4, 5)])
    hits = [h for h in hits if h[1] != 0 or not len(others) or np.abs(others - h[0]).min() > 0.025
            or h[2] >= NMF_SNARE_COINC or snare_noise(h[0]) >= NMF_SNARE_NOISE]
    # envelope para andamento e batidas (na taxa de 100 quadros/s das funções de tempo)
    env = sum(envs)
    r = int(round(NMF_FPS / FPS))                   # 200 -> 100 quadros/s pegando o máximo (não perde picos)
    env = env[: len(env) // r * r].reshape(-1, r).max(1)
    return hits, env


def tempo(hits, env, hint=None):
    """Andamento e fase pelos ataques: a grade de semicolcheias que mais encaixa nas batidas."""
    t = np.array([h[0] for h in hits])
    w = np.array([h[2] for h in hits])
    w = w / (w.max() + 1e-9)

    def score(bpm):
        step = 60 / bpm / 4
        best = (-1, 0)
        for ph in np.linspace(0, step, 24, endpoint=False):
            d = ((t - ph + step / 2) % step) - step / 2
            s = float((w * np.exp(-(d ** 2) / (2 * 0.012 ** 2))).sum())
            if s > best[0]:
                best = (s, ph)
        return best

    # 1) candidatos pela autocorrelação do envelope
    ac = np.correlate(env - env.mean(), env - env.mean(), "full")[len(env) - 1:]
    cands = []
    for bpm in np.arange(60, 190, 1.0):
        lag = FPS * 60 / bpm
        i = int(round(lag))
        if i < len(ac):
            cands.append((ac[i] / ac[0] * (1.0 if 72 <= bpm <= 165 else 0.7), bpm))
    cands.sort(reverse=True)
    pool = [b for _, b in cands[:6]]
    if hint:
        pool = [hint]   # o andamento gravado no arquivo pelo autor vale mais que a estimativa
    pool = [b for b in pool if 55 <= b <= 200]
    best = max(((score(b)[0], b) for b in pool))
    bpm = best[1]
    # 2) refino fino
    fine = max(((score(b)[0], b) for b in np.arange(bpm * 0.95, bpm * 1.05, 0.03)))
    bpm = float(fine[1])
    # oitava do andamento: a grade no dobro sempre "encaixa" mais batidas; entre 70 e 145 BPM fica o
    # tempo que um baterista conta, a não ser que a metade explique bem pior as batidas
    if not hint:
        while bpm > 145 and score(bpm / 2)[0] >= 0.8 * score(bpm)[0]:
            bpm /= 2
        while bpm < 66 and score(bpm * 2)[0] >= 1.15 * score(bpm)[0]:
            bpm *= 2
    return bpm, score(bpm)[1]


def beat_track(env, bpm, tightness=None):
    """Batidas de uma gravação sem metrônomo. Roda de novo com o andamento médio das batidas achadas:
    se a primeira estimativa estava uns % fora, a grade não vai escorregando ao longo da música."""
    tightness = BEAT_TIGHT if tightness is None else tightness
    beats = _beat_dp(env, bpm, tightness)
    for _ in range(2):
        b2 = 60 / float(np.median(np.diff(beats)))
        if abs(b2 / bpm - 1) < 0.004:
            break
        bpm = b2
        beats = _beat_dp(env, bpm, tightness)
    return beats


def _beat_dp(env, bpm, tightness):
    """Programação dinâmica sobre os ataques, preferindo intervalos perto do andamento médio (Ellis, 2007)."""
    P = FPS * 60 / bpm
    e = env / (env.std() + 1e-9)
    n = len(e)
    lo, hi = max(1, int(P * 0.6)), int(P * 1.6)
    score = e.astype(np.float64).copy()
    back = np.full(n, -1)
    lags = np.arange(lo, hi + 1)
    pen = -tightness * np.log(lags / P) ** 2
    for t in range(hi, n):
        cand = score[t - lags] + pen
        j = int(np.argmax(cand))
        score[t] = e[t] + cand[j]
        back[t] = t - lags[j]
    tail = int(P)
    t = int(np.argmax(score[-tail:])) + n - tail
    beats = [t]
    while back[t] >= 0:
        t = back[t]
        beats.append(t)
    return np.array(beats[::-1], float) / FPS


def to_bars_beats(hits, beats, dur, phase=None):
    """Encaixa as batidas na grade que acompanha o andamento real: cada tempo vira 4 semicolcheias.
    phase: em qual tempo da lista começa o compasso (quando já se sabe, ex.: Beat This!); senão adivinha."""
    def place(t):
        i = int(np.searchsorted(beats, t)) - 1
        if i < 0 or i >= len(beats) - 1:
            return None
        frac = (t - beats[i]) / (beats[i + 1] - beats[i])
        s = int(round(frac * 4))
        if s == 4:
            i, s = i + 1, 0
        return i, s
    # primeiro tempo do compasso: bumbo no 1 e no 3, caixa no 2 e no 4
    best = None
    for o in range(4):
        sc = 0.0
        for t, pad, _ in hits:
            q = place(t)
            if not q or q[1]:
                continue
            bi = (q[0] - o) % 4
            sc += (1 if bi in (0, 2) else -0.3) if pad == "k" else (1.3 if bi in (1, 3) else -0.5) if pad == 0 else 0
        if best is None or sc > best[0]:
            best = (sc, o)
    o = best[1] if phase is None else int(phase)
    use = beats[o:]
    nbars = (len(use) - 1) // 4 + 1
    full = [dict() for _ in range(nbars)]
    strength = {}
    placed = []                      # (instante real, peça, compasso, passo): o timing da gravação
    for t, pad, w in hits:
        q = place(t)
        if not q:
            continue
        step = (q[0] - o) * 4 + q[1]
        if step < 0:
            continue
        bar, s = divmod(step, 16)
        if bar >= nbars:
            continue
        key = str(pad) if pad != "k" else "k"
        row = list(full[bar].get(key, "." * 16))
        if row[s] == "x":
            continue
        row[s] = "x"
        full[bar][key] = "".join(row)
        strength[(bar, s, key)] = max(w, strength.get((bar, s, key), 0))
        placed.append((round(float(t), 3), key, bar, s))
    easy = simplify(full, strength)
    while full and not full[-1]:
        full.pop(); easy.pop()
    # instantes exatos de cada nota (o painel toca/julga por eles); a versão fácil só leva as notas que ficaram nela
    raw_open = getattr(transcribe, "open_times", set())
    # Chimbal aberto segue a música: abre no mesmo lugar do compasso em cada repetição (ex.: no "e" do 4)
    # ou a parte inteira é aberta. Em cada bloco de 8 compassos, cada posição vota: aberto só se abriu na
    # maioria das vezes ali; um aberto solto no meio de fechados era rabo de prato/caixa, vira fechado.
    votes = {}
    for t, key, b, s in placed:
        if key == "4":
            v = votes.setdefault((b // 8, s), [0, 0])
            v[0] += t in raw_open
            v[1] += 1
    def is_open(t, b, s):
        o, n = votes.get((b // 8, s), (0, 0))
        return o / n >= OPEN_VOTE if n >= 3 else (t in raw_open and o == n)
    opens = {t for t, key, b, s in placed if key == "4" and is_open(t, b, s)}
    mark = lambda t, key: [t, key, 1] if key == "4" and t in opens else [t, key]   # 1 = chimbal aberto
    times_full = [mark(t, key) for t, key, b, s in placed if b < len(full)]
    # fácil: cada colcheia marcada leva a primeira batida real daquela colcheia (com o instante dela)
    times_easy, used = [], set()
    for t, key, b, s in placed:
        s8 = s - s % 2
        if b < len(easy) and easy[b].get(key, "." * 16)[s8] == "x" and (b, key, s8) not in used:
            used.add((b, key, s8))
            times_easy.append(mark(t, key))
    to_bars_beats.times = (times_full, times_easy)
    to_bars_beats.strength = strength
    to_bars_beats.open_steps = {(b, s) for t, key, b, s in placed if key == "4" and t in opens}
    return use, full, easy


# ---------- padrão limpo e níveis (suas músicas) ----------
def _hits(row, keys=("k", "0")):
    return {(k, i) for k in keys for i, ch in enumerate(row.get(k, "")) if ch == "x"}


def regularize(full, win=4):
    """O baterista repete o groove; o detector às vezes perde uma batida (chimbal com buraco) ou pega uma
    que não existe (toque solto). Cada compasso é comparado com os vizinhos que têm o mesmo groove
    (bumbo e caixa parecidos): o que se repete na maioria vira padrão, o que só aparece ali e é raro sai.
    Viradas (compasso diferente dos vizinhos) ficam como estão."""
    def sim(a, b):
        A, B = _hits(a), _hits(b)
        if not A and not B:
            return 1.0
        return len(A & B) / max(1, len(A | B))
    keys = sorted({k for row in full for k in row})
    out = []
    for b, row in enumerate(full):
        if not row:
            out.append({})
            continue
        nb = [full[j] for j in range(max(0, b - win), min(len(full), b + win + 1)) if full[j] and (j == b or sim(full[j], row) >= 0.5)]
        new = {}
        for key in keys:
            cur = list(row.get(key, "." * 16))
            if len(nb) >= 3 and key in ("4", "6", "0", "k"):
                for st in range(16):
                    f = sum(r.get(key, "." * 16)[st] == "x" for r in nb) / len(nb)
                    if key in ("4", "6"):          # prato de condução: contínuo
                        if f >= 0.5:
                            cur[st] = "x"
                        elif f <= 0.25:
                            cur[st] = "."
                    elif f >= 0.67:                # bumbo/caixa: completa o que falhou no padrão
                        cur[st] = "x"
                    elif f <= 0.15 and len(nb) >= 5:   # e tira o toque solto num groove bem estável
                        cur[st] = "."
            if "x" in cur:
                new[key] = "".join(cur)
        out.append(new)
    return out


def basic(R):
    """Versão básica de verdade: chimbal (ou ride) só nos tempos, caixa no 2 e no 4, bumbo no 1 e no 3.
    Segue a música (só toca onde a bateria toca e no prato que ela usa), sem viradas nem tons."""
    out = []
    for row in R:
        if not row:
            out.append({})
            continue
        new = {}
        cym = "6" if row.get("6", "").count("x") > row.get("4", "").count("x") else "4"
        c = row.get(cym, "")
        crash = row.get("5", "")[:1] == "x"
        hat = ["."] * 16
        for q in range(4):
            if "x" in c[q * 4:q * 4 + 4] and not (q == 0 and crash):
                hat[q * 4] = "x"
        sn, kk = row.get("0", "." * 16), row.get("k", "." * 16)
        sp = ["."] * 16
        back = [p for p in (4, 12) if "x" in sn[p - 1:p + 2]]
        if back:
            for p in back:
                sp[p] = "x"
        else:   # caixa fora do 2 e 4 (ex.: sertanejo): as duas primeiras, na colcheia
            for i in [i - i % 2 for i, ch in enumerate(sn) if ch == "x"][:2]:
                sp[i] = "x"
        kp = ["."] * 16
        ks = [p for p in (0, 8) if "x" in kk[max(0, p - 1):p + 2]]
        if ks:
            for p in ks:
                kp[p] = "x"
        elif "x" in kk:
            i = kk.index("x")
            kp[i - i % 2] = "x"
        for key, arr in ((cym, hat), ("0", sp), ("k", kp)):
            if "x" in arr:
                new[key] = "".join(arr)
        if crash:
            new["5"] = "x" + "." * 15
        # nenhum tempo com bateria fica vazio: ganha uma nota no tempo (prato de condução, bumbo, caixa;
        # virada de tom vira caixa)
        for q in range(4):
            sl = slice(q * 4, q * 4 + 4)
            if not any("x" in pat[sl] for pat in row.values()) or any("x" in pat[sl] for pat in new.values()):
                continue
            has = [k for k in row if "x" in row[k][sl]]
            key = next((k for k in (cym, "k", "0", "5", "6", "4") if k in has), "0")
            r = list(new.get(key, "." * 16))
            r[q * 4] = "x"
            new[key] = "".join(r)
        out.append(new)
    return out


def grid_times(bars, beats, open_steps=(), raw=None, snap=0.07, lag=0.0):
    """Instante de cada nota. Se o baterista bateu ali (batida detectada da mesma peça a até 70 ms da grade),
    vale o instante real dele: o baterista não toca robótico e quem toca junto com o disco bate no instante
    real. Só a nota que o padrão completou (não detectada) fica no lugar da grade."""
    out = []
    n = len(beats)
    raw = raw or {}
    for b, row in enumerate(bars):
        for key, pat in row.items():
            for st, ch in enumerate(pat):
                if ch != "x":
                    continue
                i = b * 4 + st // 4
                if i >= n:
                    continue
                d = beats[i + 1] - beats[i] if i + 1 < n else beats[i] - beats[i - 1]
                t = float(beats[i] + (st % 4) / 4 * d)
                r = raw.get(key)
                if r is not None and len(r):
                    j = int(np.searchsorted(r, t))
                    near = min((abs(r[x] - t), r[x]) for x in (j - 1, j) if 0 <= x < len(r))
                    if near[0] <= snap:
                        t = float(near[1])
                t = round(t + lag, 3)              # atraso do detector (todas as notas, detectadas ou completadas)
                out.append([t, key, 1] if key == "4" and (b, st) in open_steps else [t, key])
    out.sort(key=lambda x: x[0])
    return out


def simplify(full, strength):
    sn = sorted(v for (b, s, k), v in strength.items() if k == "0")
    ghost = sn[int(len(sn) * 0.25)] if sn else 0
    easy = []
    for bar, row in enumerate(full):
        out = {}
        for key, pat in row.items():
            p = ["."] * 16
            for s, ch in enumerate(pat):
                if ch != "x":
                    continue
                if key == "0" and s not in (4, 12) and strength.get((bar, s, key), 0) < ghost:
                    continue                    # nota fraca (ghost) sai da versão fácil; a do 2 e 4 fica sempre
                p[s - s % 2] = "x"              # semicolcheia junta na colcheia: menos notas, mas a virada continua lá
            if "x" in p:
                out[key] = "".join(p)
        # nenhum tempo com bateria fica vazio na fácil: volta a nota mais forte daquele tempo
        for beat in range(4):
            sl = slice(beat * 4, beat * 4 + 4)
            if any("x" in pat[sl] for pat in out.values()):
                continue
            cands = [(strength.get((bar, s, key), 0), key, s) for key, pat in row.items() for s in range(beat * 4, beat * 4 + 4) if pat[s] == "x"]
            if cands:
                _, key, s = max(cands)
                r = list(out.get(key, "." * 16))
                r[s - s % 2] = "x"
                out[key] = "".join(r)
        easy.append(out)
    for rows in (full, easy):
        for row in rows:
            pat = row.get("4")
            if pat and sum(pat[s] == "x" for s in range(0, 16, 2)) >= 6:   # só completa colcheias com 1 ou 2 engolidas
                row["4"] = "".join("x" if (s % 2 == 0 or pat[s] == "x") and (rows is full or s % 2 == 0) else "." for s in range(16))
    return easy


def to_bars(hits, bpm, phase, dur):
    step = 60 / bpm / 4
    beat = step * 4
    # onde começa o compasso, entre as 16 semicolcheias: bumbo no 1 e no 3, caixa no 2 e no 4,
    # chimbal nas colcheias (a grade de semicolcheias sozinha não diz qual delas é o tempo)
    best = None
    for o in range(16):
        s = 0.0
        for t, pad, _ in hits:
            k = round((t - phase) / step)
            if abs(t - phase - k * step) > step * 0.35:
                continue
            pos = (k - o) % 16
            if pad == "k":
                s += 1 if pos in (0, 8) else 0.3 if pos % 4 == 0 else -0.25
            elif pad == 0:
                s += 1.3 if pos in (4, 12) else 0.2 if pos % 4 == 0 else -0.35
            elif pad == 4:
                s += 0.3 if pos % 2 == 0 else -0.15
        if best is None or s > best[0]:
            best = (s, o)
    t0 = (phase + best[1] * step) % (4 * beat)
    nbars = int(np.ceil((dur - t0) / (4 * beat))) + 1
    full = [dict() for _ in range(nbars)]
    strength = {}
    for t, pad, w in hits:
        k = round((t - t0) / step)
        if k < 0 or abs(t - t0 - k * step) > step * 0.4:
            continue
        bar, s = divmod(k, 16)
        if bar >= nbars:
            continue
        key = str(pad) if pad != "k" else "k"
        row = list(full[bar].get(key, "." * 16))
        row[s] = "x"
        full[bar][key] = "".join(row)
        strength[(bar, s, key)] = max(w, strength.get((bar, s, key), 0))
    # versão fácil: só colcheias, sem notas fracas (ghost notes) e prato só no começo do compasso
    sn = sorted(v for (b, s, k), v in strength.items() if k == "0")
    ghost = sn[int(len(sn) * 0.25)] if sn else 0
    easy = []
    for bar, row in enumerate(full):
        out = {}
        for key, pat in row.items():
            p = []
            for s, ch in enumerate(pat):
                keep = ch == "x" and s % 2 == 0
                if key == "0" and strength.get((bar, s, key), 0) < ghost:
                    keep = False
                if key == "5" and s != 0:
                    keep = False
                p.append("x" if keep else ".")
            if "x" in p:
                out[key if key != "5" else "4" if "4" not in row else "5"] = "".join(p)
        easy.append(out)
    # chimbal baixo some atrás da caixa e do bumbo: se o compasso tem chimbal em pelo menos 3
    # colcheias, completa as 8 (é assim que se toca; senão a nota "some" e confunde)
    for rows in (full, easy):
        for row in rows:
            pat = row.get("4")
            if pat and sum(pat[s] == "x" for s in range(0, 16, 2)) >= 6:   # só completa colcheias com 1 ou 2 engolidas
                row["4"] = "".join("x" if (s % 2 == 0 or pat[s] == "x") and (rows is full or s % 2 == 0) else "." for s in range(16))
    while full and not full[-1]:
        full.pop(); easy.pop()
    return t0, full, easy


def write_ogg(path, data):
    """OGG em blocos pequenos: gravar tudo de uma vez derruba o libsndfile com áudio longo."""
    data = np.ascontiguousarray(np.clip(data, -1, 1), dtype=np.float32)
    tmp = path.with_suffix(".tmp")
    with sf.SoundFile(tmp, "w", SR, data.shape[1], format="OGG", subtype="VORBIS") as f:
        for i in range(0, len(data), 8192):
            f.write(data[i:i + 8192])
    tmp.replace(path)


def process(sid, title, style):
    folder = OUT / sid
    folder.mkdir(parents=True, exist_ok=True)
    src = OUT / "src" / f"{sid}.mp3"
    src.parent.mkdir(parents=True, exist_ok=True)
    download(title, src)
    band_p, drum_p = folder / "banda.ogg", folder / "bateria.ogg"
    if not (band_p.exists() and drum_p.exists()):
        log("separando a bateria:", title)
        band, drums = separate(src)
        write_ogg(band_p, band)
        write_ogg(drum_p, drums)
    drums, _ = sf.read(drum_p, dtype="float32", always_2d=True)
    dur = len(drums) / SR
    rms = float(np.sqrt((drums ** 2).mean()))
    if rms < 0.01:
        log("  sem bateria suficiente, pulando", title, rms)
        return None
    hits, env = transcribe(drums)
    bpm, phase = tempo(hits, env, id3_bpm(src))
    t0, full, easy = to_bars(hits, bpm, phase, dur)
    nps = sum(p.count("x") for bar in easy for p in bar.values()) / max(1, dur)
    log(f"  {title}: {bpm:.2f} BPM, início {t0:.2f} s, {len(full)} compassos, {len(hits)} batidas, {nps:.1f} notas/s (fácil)")
    return {"id": sid, "title": title, "artist": ARTIST, "style": style, "license": LICENSE,
            "source": BASE + urllib.parse.quote(title) + ".mp3", "bpm": round(bpm, 2), "t0": round(t0, 3),
            "dur": round(dur, 1), "nps": round(nps, 2), "full": full, "easy": easy}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    only = set(sys.argv[1:])
    cat_p = OUT / "catalogo.json"
    cat = {s["id"]: s for s in json.loads(cat_p.read_text(encoding="utf-8"))} if cat_p.exists() else {}
    for sid, title, style in SONGS:
        if only and sid not in only:
            continue
        try:
            r = process(sid, title, style)
        except Exception as e:  # uma música com problema não para as outras
            log("  erro em", title, repr(e))
            continue
        if r:
            cat[sid] = r
        cat_p.write_text(json.dumps(sorted(cat.values(), key=lambda s: s["nps"]), ensure_ascii=False), encoding="utf-8")
    (OUT / "CREDITOS.txt").write_text(
        "Músicas: Kevin MacLeod (incompetech.com), licença Creative Commons: By Attribution 4.0\n"
        "http://creativecommons.org/licenses/by/4.0/\n"
        "Bateria separada com Demucs (htdemucs) para treino; notas tiradas da bateria original.\n"
        + "\n".join(f'"{t}" Kevin MacLeod (incompetech.com)' for _, t, _ in SONGS) + "\n", encoding="utf-8")
    log("pronto:", len(cat), "músicas")


if __name__ == "__main__":
    main()
