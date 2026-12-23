"""Transcrição com modelos treinados, no lugar do detector por faixas de frequência.

- ADTOF (Zehren et al., treinado em fases de jogos de ritmo; porte PyTorch de xavriley/ADTOF-pytorch):
  diz QUAIS peças tocaram e quando: bumbo, caixa, tons, chimbal e pratos.
- Beat This! (CPJKU, ISMIR 2024): acha cada TEMPO e o início de cada COMPASSO na gravação inteira.

Medido numa bateria sintética com instantes conhecidos (4 kits, groove com viradas, andamento variando):
ADTOF acha 93-100% das batidas de cada peça e adianta ~7 ms; o detector antigo achava 56% do chimbal e
4% dos pratos, e não tinha tons.
"""
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
ADTOF_LAG = 0.007      # o ADTOF marca a batida ~7 ms antes do som (medido com bateria sintética)
NAMES = {35: "k", 38: 0, 47: "tom", 42: 4, 49: "prato"}


def _ssl():
    try:   # certificados do Windows (o Python sozinho não confia na cadeia HTTPS desta máquina)
        import truststore
        truststore.inject_into_ssl()
    except ImportError:
        pass


def beats_downbeats(audio_path):
    """Tempos e inícios de compasso (segundos) da gravação inteira (banda + bateria)."""
    _ssl()
    from beat_this.inference import File2Beats
    beats, downs = File2Beats(checkpoint_path="final0", device="cpu", dbn=False)(str(audio_path))
    return np.asarray(beats, dtype=float), np.asarray(downs, dtype=float)


def _centroid(x, t):
    seg = x[int(t * SR): int(t * SR) + int(0.08 * SR)]
    if len(seg) < 512:
        return 0.0
    spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
    f = np.fft.rfftfreq(len(seg), 1 / SR)
    lo = (f > 40) & (f < 2000)          # região do corpo do tom
    return float((spec[lo] * f[lo]).sum() / (spec[lo].sum() + 1e-9))


def drum_hits(drum_path, drums, beat_period, old_open=()):
    """Batidas da bateria separada: [(instante, peça, força 0-1)].
    Peças: "k" bumbo, 0 caixa, 1/2/3 tons (agudo, médio, surdo pelo timbre), 4 chimbal, 5 crash, 6 ride.
    old_open: instantes que o detector antigo marcou como chimbal aberto (ele mede o som que se prolonga)."""
    from adtof_pytorch import transcribe_to_midi, PeakPicker, FRAME_RNN_THRESHOLDS, LABELS_5
    act = transcribe_to_midi(str(drum_path), str(Path(tempfile.gettempdir()) / "badrums_adtof.mid"), device="cpu", return_activations=True)
    peaks = PeakPicker(FRAME_RNN_THRESHOLDS, fps=100).pick(act, LABELS_5)[0]
    a = act[0]
    x = drums.mean(1) if drums.ndim == 2 else drums
    hits = []
    for ci, lab in enumerate(LABELS_5):
        for t in peaks[lab]:
            fr = min(len(a) - 1, int(round(t * 100)))
            w = float(a[max(0, fr - 1): fr + 2, ci].max())
            hits.append([round(float(t) + ADTOF_LAG, 3), NAMES[lab], w])
    # tons: um só tipo no modelo; separa em agudo/médio/surdo pelo timbre de cada batida
    toms = [h for h in hits if h[1] == "tom"]
    if toms:
        cen = np.array([_centroid(x, h[0]) for h in toms])
        spread = np.percentile(cen, 90) / max(1.0, np.percentile(cen, 10))
        if spread < 1.25:                       # todos parecidos: um tom só
            for h in toms:
                h[1] = 2
        else:
            lo, hi = np.percentile(cen, [33, 67])
            for h, c in zip(toms, cen):
                h[1] = 1 if c >= hi else 3 if c <= lo else 2
    # pratos: condução (várias batidas seguidas, perto umas das outras) = ride; batida solta = crash
    cym = sorted(h[0] for h in hits if h[1] == "prato")
    ct = np.array(cym)
    for h in hits:
        if h[1] == "prato":
            near = np.sum(np.abs(ct - h[0]) < 1.1 * beat_period) - 1
            h[1] = 6 if near >= 2 else 5
    hits.sort(key=lambda h: h[0])
    # chimbal aberto: o do detector antigo a até 35 ms vale para a batida do ADTOF
    oo = np.array(sorted(old_open))
    opens = set()
    if len(oo):
        for h in hits:
            if h[1] == 4:
                j = int(np.searchsorted(oo, h[0]))
                if any(0 <= k < len(oo) and abs(oo[k] - h[0]) < 0.035 for k in (j - 1, j)):
                    opens.add(h[0])
    return [tuple(h) for h in hits], opens


def phase_of(beats, downs):
    """Em qual tempo (0-3) da lista começa o compasso: o que a maioria dos inícios de compasso diz."""
    if not len(downs) or len(beats) < 4:
        return 0
    votes = np.zeros(4)
    for d in downs:
        i = int(np.argmin(np.abs(beats - d)))
        if abs(beats[i] - d) < 0.08:
            votes[i % 4] += 1
    return int(np.argmax(votes))


def mix_path(band_p, drum_p):
    """WAV temporário com banda + bateria (o Beat This! ouve a música inteira)."""
    band, sr = sf.read(band_p, dtype="float32", always_2d=True)
    drums, _ = sf.read(drum_p, dtype="float32", always_2d=True)
    n = min(len(band), len(drums))
    out = Path(tempfile.gettempdir()) / "badrums_mix.wav"
    sf.write(out, band[:n] + drums[:n], sr)
    return out
