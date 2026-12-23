"""Suas músicas: transforma um arquivo de áudio SEU (MP3/WAV/FLAC) em faixa de treino.

Tudo roda no seu computador: o Demucs tira a bateria da gravação, e as notas saem da bateria original
(mesmo processo de tools/catalogo.py). Resultado em painel/sounds/suas/<id>/{banda,bateria}.ogg e
painel/sounds/suas/suas.json, que o painel lê ao abrir.

Uso: .venv\\Scripts\\python.exe tools\\suas_musicas.py "C:\\caminho\\da\\musica.mp3" [...]
"""
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogo as C  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "suas"


def slug(text):
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:48] or "musica"


def id3_text(path, frame):
    """Lê um campo de texto da etiqueta ID3v2 (título TIT2, artista TPE1)."""
    data = Path(path).read_bytes()[:300000]
    if data[:3] != b"ID3":
        return None
    v = data[3]
    size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
    pos = 10
    while pos + 10 < min(size + 10, len(data)):
        fid = data[pos:pos + 4]
        fs = data[pos + 4:pos + 8]
        fsize = ((fs[0] << 21) | (fs[1] << 14) | (fs[2] << 7) | fs[3]) if v == 4 else int.from_bytes(fs, "big")
        if not fid.strip(b"\x00") or fsize <= 0:
            break
        if fid == frame.encode():
            body = data[pos + 10:pos + 10 + fsize]
            enc, raw = body[0], body[1:]
            codec = {0: "latin1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}.get(enc, "latin1")
            return raw.decode(codec, "ignore").strip("\x00 \ufeff") or None
        pos += 10 + fsize
    return None


JUNK = re.compile(r"\s*[\(\[][^)\]]*(lyrics|letra|hd|hq|remaster|studio version|official|video|audio|clipe|ao vivo|live|lançamento|lancamento)[^)\]]*[\)\]]"
                  r"|\s*high quality\s*|^\s*(lyric video|clipe oficial|v[ií]deo oficial)\s*[-:|]?\s*", re.I)


def clean_name(stem):
    """'Guns N' Roses - Don't Cry (Lyrics)' -> ('Don't Cry', "Guns N' Roses")."""
    s = JUNK.sub("", stem).replace("_", " ").strip(" -@")
    s = re.sub(r"\s+", " ", s)
    if " - " in s:
        artist, title = s.split(" - ", 1)
        return title.strip(" -@"), artist.strip(" -@")
    return s, ""


KITS = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "kits"


def timbre(x, sr=C.SR):
    """Brilho (centróide), peso do grave e quanto o som dura, de um trecho que começa no ataque."""
    x = x[: int(0.4 * sr)]
    if len(x) < 2048:
        x = np.pad(x, (0, 2048 - len(x)))
    spec = np.abs(np.fft.rfft(x[:4096] * np.hanning(min(4096, len(x)))[: len(x[:4096])], 4096))
    f = np.fft.rfftfreq(4096, 1 / sr)
    cen = float((spec * f).sum() / (spec.sum() + 1e-9))
    low = float(spec[f < 150].sum() / (spec.sum() + 1e-9))
    env = np.convolve(x ** 2, np.ones(441) / 441, "same")
    pk = env.max() + 1e-12
    after = np.where(env[np.argmax(env):] < pk * 0.01)[0]
    decay = float(after[0] / sr) if len(after) else 0.4
    return np.array([np.log(cen + 1), low * 4, decay * 6])


def match_kit(drums, hits):
    """Kit nosso com o som mais parecido com a bateria da gravação (bumbo, caixa e chimbal)."""
    x = drums.mean(1)
    feats = {}
    for key, pad in (("k", "k"), ("s", 0), ("h", 4)):
        ts = [t for t, p, w in hits if p == pad and w > 0.8][:60]
        others = [t for t, p, _ in hits if p != pad]
        clean = [t for t in ts if not others or min(abs(o - t) for o in others) > 0.08] or ts
        if clean:
            feats[key] = np.median([timbre(x[int(t * C.SR):int(t * C.SR) + int(0.4 * C.SR)]) for t in clean[:30]], 0)
    best = None
    # gravação de banda: só kits acústicos (lo-fi, 808 e eletrônica são efeitos, não baterias de banda)
    for kit in sorted(d.name for d in KITS.iterdir() if (d / "0.wav").exists() and d.name in ("acustica", "rock", "metal", "blues", "funk", "jazz")):
        d = 0.0
        for key, n in (("k", 7), ("s", 0), ("h", 4)):
            if key not in feats:
                continue
            y, _ = sf.read(KITS / kit / f"{n}.wav", dtype="float32")
            y = y if y.ndim == 1 else y.mean(1)
            d += float(np.abs(timbre(y) - feats[key]).sum()) * (1.5 if key == "s" else 1)
        if best is None or d < best[0]:
            best = (d, kit)
    return best[1] if best else None


def process_file(path):
    path = Path(path)
    t_guess, a_guess = clean_name(path.stem)
    tag_title, tag_artist = id3_text(path, "TIT2"), id3_text(path, "TPE1")
    title = JUNK.sub("", tag_title).strip() if tag_title else t_guess
    artist = tag_artist or a_guess
    sid = slug(title)
    folder = OUT / sid
    folder.mkdir(parents=True, exist_ok=True)
    src = OUT / "src" / (sid + path.suffix.lower())
    src.parent.mkdir(parents=True, exist_ok=True)
    if path.resolve() != src.resolve():
        shutil.copyfile(path, src)
    band_p, drum_p = folder / "banda.ogg", folder / "bateria.ogg"
    if not (band_p.exists() and drum_p.exists()):
        C.log("separando a bateria:", title)
        print("ETAPA:separando", flush=True)
        band, drums = C.separate(src)
        C.write_ogg(band_p, band)
        C.write_ogg(drum_p, drums)
    print("ETAPA:notas", flush=True)
    # mesmo caminho do --refazer: notas por timbre, tempo exato, grade que segue a banda e kit parecido
    return {"id": sid, "title": title, "artist": artist, "style": "Sua música", "license": "arquivo seu (uso pessoal)", **notes_for(sid, src)}


def backbeat_tempo(hits, bpm):
    """A caixa forte cai no 2 e no 4 (a cada 2 tempos). Se no andamento estimado ela vem a cada 4
    tempos, o andamento contado está dobrado (balada lida em colcheias): usa a metade."""
    sn = np.array([t for t, p, w in hits if p == 0 and w > 0.9])
    if len(sn) < 16 or bpm < 100:
        return bpm
    gaps = np.diff(sn) / (60 / bpm)
    gaps = gaps[(gaps > 1.5) & (gaps < 6)]
    if len(gaps) < 8:
        return bpm
    near4 = np.mean(np.abs(gaps - 4) < 0.5)
    near2 = np.mean(np.abs(gaps - 2) < 0.4)
    return bpm / 2 if near4 > 0.45 and near4 > near2 * 1.5 else bpm


def plausible(full):
    """Quanto a grade parece música (0 a 3): chimbal nas colcheias, caixa no 2 e 4 (no 1 e 3 vale menos) e
    bumbo em cima dos tempos. O bumbo segura grooves com a caixa no contratempo (sertanejo, arrocha)."""
    rows = full[4:] or full
    def frac(key, score):
        v = [score(s) for row in rows for s, ch in enumerate(row.get(key, "")) if ch == "x"]
        return float(np.mean(v)) if v else 0.5
    return (frac("4", lambda s: s % 2 == 0) + frac("0", lambda s: 1.0 if s in (4, 12) else 0.4 if s in (0, 8) else 0.0)
            + frac("k", lambda s: s % 4 == 0))


def best_grid(hits, env, bpm, dur):
    """O andamento estimado às vezes cai numa razão errada (4/3, dobro...) ou a grade fica meio tempo
    deslocada (caixa e metrônomo no contratempo). Testa as razões vizinhas e a grade deslocada meio tempo
    e fica com a que põe chimbal, caixa e bumbo no lugar, só trocando quando a diferença é clara."""
    def run(b, shift):
        beats = C.beat_track(env, b)
        if shift:                       # meio tempo depois: o contratempo vira o tempo
            beats = (beats[:-1] + beats[1:]) / 2
        out = C.to_bars_beats(hits, beats, dur)
        return out, C.to_bars_beats.times, plausible(out[1]), C.to_bars_beats.strength, C.to_bars_beats.open_steps
    def tempo_of(r):
        return 60 / float(np.median(np.diff(r[0][0])))
    base = run(bpm, False)
    best, best_k = base, (bpm, False)
    for r in (1, 0.75, 4 / 3, 2 / 3, 1.5, 0.5, 2):
        b = bpm * r
        if not 55 <= b <= 200:
            continue
        for shift in (False, True):
            if r == 1 and not shift:
                continue
            cand = run(b, shift)
            if cand[2] > best[2] + 0.3:
                best, best_k = cand, (b, shift)
    # o dobro sempre encaixa: acima de 145 conta na metade, como as referências contam (ex.: Tempo Perdido 92)
    if tempo_of(best) > 145:
        halves = [run(best_k[0] / 2, s) for s in (False, True)]
        k = 1 if halves[1][2] > halves[0][2] else 0   # as notas são as mesmas; muda só a contagem
        best, best_k = halves[k], (best_k[0] / 2, k == 1)
    if abs(tempo_of(best) - tempo_of(base)) > 1 or best_k[1]:
        C.log(f"  grade corrigida: {tempo_of(base):.1f} -> {tempo_of(best):.1f} BPM{' (meio tempo deslocada)' if best_k[1] else ''}"
              f" (encaixe {base[2]:.2f} -> {best[2]:.2f})")
    # a grade escolhida pode não ser a última testada: devolve os dados dela
    C.to_bars_beats.times, C.to_bars_beats.strength, C.to_bars_beats.open_steps = best[1], best[3], best[4]
    return best[0]


def model_grid(sid, drums, dur):
    """Notas pelo ADTOF e grade pelo Beat This! (ver tools/modelos.py). Devolve o mesmo que best_grid
    mais as batidas, já no instante do som (o atraso de cada modelo foi compensado)."""
    import modelos as M
    band_p, drum_p = OUT / sid / "banda.ogg", OUT / sid / "bateria.ogg"
    beats, downs = M.beats_downbeats(M.mix_path(band_p, drum_p))
    if 60 / float(np.median(np.diff(beats))) > 145:
        # acima de 145 conta na metade (como as referências): fica a metade dos tempos que tem mais inícios de compasso
        pick = max((beats[k::2] for k in (0, 1)), key=lambda b: sum(np.min(np.abs(b - d)) < 0.08 for d in downs))
        beats = pick
    bp = float(np.median(np.diff(beats)))
    C.transcribe(drums)                                     # só para o chimbal aberto (som que se prolonga)
    hits, opens = M.drum_hits(drum_p, drums, bp, getattr(C.transcribe, "open_times", set()))
    # força relativa por peça (mediana = 1), como o detector antigo
    for pad in {h[1] for h in hits}:
        med = float(np.median([h[2] for h in hits if h[1] == pad])) or 1.0
        hits = [(t, p, w / med if p == pad else w) for t, p, w in hits]
    # a grade dos tempos encaixa no instante em que o baterista bate bumbo e caixa nos tempos
    d = [t - beats[np.argmin(np.abs(beats - t))] for t, p, _ in hits if p in ("k", 0)]
    d = [x for x in d if abs(x) < 0.05]
    if len(d) > 20:
        beats = beats + float(np.clip(np.median(d), -0.04, 0.04))
    # balada contada no dobro (ex.: Don't Cry em 125 em vez de 62,5): a caixa cai no 3 em vez do 2 e 4.
    # Testa contar na metade e só troca quando o encaixe (chimbal, caixa no 2 e 4, bumbo no tempo) melhora claro.
    cands = [beats]
    if 60 / bp >= 100:
        cands += [beats[k::2] for k in (0, 1)]
    scored, half_feel = [], False
    for b in cands:
        C.transcribe.open_times = opens
        full_b = C.to_bars_beats(hits, b, dur, phase=M.phase_of(b, downs))[1]
        scored.append((plausible(full_b), len(scored), b))
        if len(scored) == 1:
            sn = [s for row in full_b for s, ch in enumerate(row.get("0", "")) if ch == "x"]
            # caixa quase toda no tempo 3 (e quase nada no 2 e 4) = balada contada no dobro
            half_feel = len(sn) > 20 and sn.count(8) > 0.6 * len(sn) and (sn.count(4) + sn.count(12)) < 0.15 * len(sn)
    best = max(scored[1:], key=lambda x: x[0], default=None)
    chosen = best[2] if best and (best[0] > scored[0][0] + 0.3 or (half_feel and best[0] > scored[0][0])) else beats
    if chosen is not beats:
        C.log(f"  contagem na metade: {60 / bp:.1f} -> {60 / float(np.median(np.diff(chosen))):.1f} BPM (encaixe {scored[0][0]:.2f} -> {best[0]:.2f})")
    C.transcribe.open_times = opens
    out = C.to_bars_beats(hits, chosen, dur, phase=M.phase_of(chosen, downs))
    return out, hits


def notes_for(sid, src=None):
    """Só a parte de ouvir a bateria (a separação já feita): notas, tempo exato e kit."""
    drums, _ = sf.read(OUT / sid / "bateria.ogg", dtype="float32", always_2d=True)
    dur = len(drums) / C.SR
    try:
        import beat_this, adtof_pytorch  # noqa: F401
        use_models = "--antigo" not in sys.argv
    except ImportError:
        use_models = False
    if use_models:
        (beats, full, _), hits = model_grid(sid, drums, dur)
        return finish_notes(sid, drums, dur, hits, beats, full, lag=0.0, regularize=False)
    # Detector por faixas de frequência para notas, andamento e batidas. O por timbre (NMF) foi melhor nas
    # faixas de teste, mas nas gravações reais (bateria separada pelo Demucs) errou o chimbal: 50-70% em
    # colcheias contra 90-99% deste. Fica guardado em catalogo.transcribe_nmf para quando melhorar.
    hits, env = C.transcribe(drums)
    hits_old = hits
    bpm, _ = C.tempo(hits_old, env, C.id3_bpm(src) if src and src.suffix == ".mp3" else None)
    bpm = backbeat_tempo(hits, bpm)
    beats, full, _ = best_grid(hits, env, bpm, dur)
    return finish_notes(sid, drums, dur, hits, beats, full, lag=C.ONSET_LAG)


def bar_activity(drums, beats, n):
    """Golpes (inícios) e energia da bateria original em cada compasso. O painel usa para tirar nota fantasma
    (bateria parada na gravação) e preencher compasso que o detector não ouviu (ver gapFix em index.html)."""
    try:
        import librosa
    except ImportError:
        return {}
    y = drums.mean(axis=1) if drums.ndim > 1 else drums
    y = librosa.resample(y, orig_sr=C.SR, target_sr=22050) if C.SR != 22050 else y
    hop = 256
    on = librosa.onset.onset_detect(y=y, sr=22050, hop_length=hop, units="time", backtrack=False, delta=0.07)
    rms = librosa.feature.rms(y=y, hop_length=hop)[0]
    tr = librosa.frames_to_time(np.arange(len(rms)), sr=22050, hop_length=hop)
    cnt, en = [], []
    for b in range(n):
        i0, i1 = b * 4, min(b * 4 + 4, len(beats) - 1)
        if i0 >= len(beats) - 1:
            cnt.append(0)
            en.append(0)
            continue
        a, z = beats[i0], beats[i1]
        m = (tr >= a) & (tr < z)
        cnt.append(int(((on >= a) & (on < z)).sum()))
        en.append(int(round(float(rms[m].mean()) * 1000)) if m.any() else 0)
    return {"barOn": cnt, "barE": en}


def finish_notes(sid, drums, dur, hits, beats, full, lag, regularize=True):
    """Daqui para frente é igual para os dois detectores: padrão limpo, três níveis e instantes de cada nota."""
    bpm = 60 / float(np.median(np.diff(beats)))
    # padrão limpo (o que o baterista repete) e três níveis: básica (tempos), média (colcheias) e completa
    strength = dict(C.to_bars_beats.strength)
    opens = C.to_bars_beats.open_steps
    # o antigo perdia batidas e o padrão dos vizinhos tapava os buracos; o ADTOF ouve quase tudo, então
    # a Completa fica só com o que o baterista tocou
    if regularize:
        full = C.regularize(full)
    med = float(np.median(list(strength.values()))) if strength else 1.0
    for b, row in enumerate(full):
        for key, pat in row.items():
            for st, ch in enumerate(pat):
                if ch == "x":
                    strength.setdefault((b, st, key), med)   # nota que o padrão completou: força média
    mid = C.simplify(full, strength)
    # média = degrau entre as duas: groove em colcheias, sem tons, e virada de caixa só nos tempos
    for row in mid:
        for key in ("1", "2", "3"):
            row.pop(key, None)
        sn = row.get("0", "")
        if sn.count("x") > 4:
            row["0"] = "".join("x" if ch == "x" and i % 4 == 0 else "." for i, ch in enumerate(sn))
    easy = C.basic(full)
    # chimbal aberto: na média e na básica vale o aberto da colcheia/tempo onde ele caía
    opens_mid = {(b, st - st % 2) for b, st in opens}
    opens_easy = {(b, st - st % 4) for b, st in opens}
    # instantes reais das batidas detectadas, por peça (as notas usam o instante do baterista)
    raw = {}
    for t, pad, _ in hits:
        raw.setdefault("k" if pad == "k" else str(pad), []).append(t)
    # lag: quanto o detector adianta a batida (o antigo, 28 ms; com os modelos já vem compensado = 0)
    raw = {k: np.array(sorted(v)) for k, v in raw.items()}
    nps = lambda bars: round(sum(p.count("x") for bar in bars for p in bar.values()) / max(1, dur), 2)
    kit = match_kit(drums, hits)
    C.log(f"  {sid}: {bpm:.1f} BPM, {len(full)} compassos, notas/s básica {nps(easy)} média {nps(mid)} completa {nps(full)}, kit {kit}")
    # a grade (linhas de tempo, metrônomo) sai do mesmo detector: vai junto com as notas para o instante do som
    return {"bpm": round(bpm, 2), "t0": round(float(beats[0]) + lag, 3), "beats": [round(float(b) + lag, 3) for b in beats], "dur": round(dur, 1),
            "nps": nps(easy), "npsMid": nps(mid), "npsFull": nps(full), "full": full, "mid": mid, "easy": easy,
            "timesFull": C.grid_times(full, beats, opens, raw, lag=lag), "timesMid": C.grid_times(mid, beats, opens_mid, raw, lag=lag),
            "timesEasy": C.grid_times(easy, beats, opens_easy, raw, lag=lag), "kit": kit,
            **bar_activity(drums, np.asarray(beats) + lag, len(full))}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    lib_p = OUT / "suas.json"
    lib = {s["id"]: s for s in json.loads(lib_p.read_text(encoding="utf-8"))} if lib_p.exists() else {}
    if sys.argv[1:] == ["--refazer"]:
        for sid, entry in lib.items():
            src = next((OUT / "src").glob(sid + ".*"), None)
            try:
                entry.update(notes_for(sid, src))
            except Exception as e:   # uma música com problema não para as outras
                C.log(f"  {sid}: ERRO {e}")
                continue
            lib_p.write_text(json.dumps(list(lib.values()), ensure_ascii=False), encoding="utf-8")
        return
    for arg in sys.argv[1:]:
        # "arquivo::Título::Artista" corrige o nome quando o arquivo não tem etiqueta
        path, *names = arg.split("::")
        r = process_file(path)
        if names and names[0]:
            r["title"] = names[0]
        if len(names) > 1 and names[1]:
            r["artist"] = names[1]
        try:   # golpes da gravação nos compassos que o detector não ouviu (tools/buracos.py)
            import buracos
            on = buracos.load_onsets(r)
            r["holes"] = buracos.holes_for(r, on)
            r["hats"] = buracos.hats_for(r, on)
        except Exception as e:
            C.log(f"  buracos: {e}")
        lib[r["id"]] = r
        lib_p.write_text(json.dumps(list(lib.values()), ensure_ascii=False), encoding="utf-8")
        print("PRONTO:" + r["id"], flush=True)


if __name__ == "__main__":
    main()
