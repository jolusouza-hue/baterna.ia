"""Baixa o MuseScore General (SoundFont, licença MIT) e extrai os kits de bateria para painel/sounds/kits.

Fonte: https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf3 (40 MB)
Cada kit vira uma pasta com um WAV por peça (caixa, tons, chimbal, pratos, bumbo).
Uso: .venv\\Scripts\\python.exe tools\\baixar_kits.py [caminho do .sf3 já baixado]
"""
import io
import struct
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

URL = "https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf3"
OUT = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "kits"
SR = 44100

# kit do painel -> (programa do banco 128 da SoundFont, processamento)
KITS = {
    "acustica": (0, None),      # Standard
    "rock": (16, None),         # Power
    "metal": (19, None),        # Power 3
    "blues": (11, None),        # Room 3 (caixa e bumbo de sala)
    "funk": (2, None),          # Standard 2 (caixa piccolo)
    "jazz": (32, None),         # Jazz
    "vassourinha": (40, None),  # Brush
    "eletronica": (24, None),   # Electronic
    "808": (25, None),          # TR-808
    "lofi": (0, "lofi"),        # Standard com filtro e menos bits
}
# no TR-808 a nota do pedal é o chimbal aberto: usa o fechado no lugar
OVERRIDES = {"808": {"hh_pedal": 42}}
# peça do painel -> nota General MIDI
NOTES = {"0": 38, "1": 48, "2": 45, "3": 43, "4": 42, "5": 49, "6": 51, "7": 36,
         "hh_open": 46, "hh_pedal": 44}
VELOCITY = 110  # camada de força usada (de 1 a 127)
MAX_SECONDS = 4.0

GEN_KEYRANGE, GEN_VELRANGE, GEN_INSTRUMENT, GEN_SAMPLE = 43, 44, 41, 53
GEN_COARSE, GEN_FINE, GEN_SCALE, GEN_ROOT, GEN_PAN, GEN_ATTEN = 51, 52, 56, 58, 17, 48


def chunks(data, start, end):
    pos = start
    while pos < end:
        cid, size = data[pos:pos + 4].decode("latin1"), struct.unpack("<I", data[pos + 4:pos + 8])[0]
        yield cid, pos + 8, size
        pos += 8 + size + (size & 1)


def parse(data):
    smpl, pdta = None, {}
    for cid, off, size in chunks(data, 12, len(data)):
        if cid != "LIST":
            continue
        kind = data[off:off + 4].decode("latin1")
        for sub, soff, ssize in chunks(data, off + 4, off + size):
            if kind == "sdta" and sub == "smpl":
                smpl = (soff, ssize)
            elif kind == "pdta":
                pdta[sub] = data[soff:soff + ssize]
    return smpl, pdta


def records(raw, size, fmt):
    return [struct.unpack(fmt, raw[i:i + size]) for i in range(0, len(raw) - size + 1, size)]


def gens(raw):
    return [(op, amt) for op, amt in records(raw, 4, "<HH")]


def zones(bags, gen_list, first, last):
    """Zonas (listas de geradores) de um preset/instrumento; a primeira sem alvo é a zona global."""
    out = []
    for b in range(first, last):
        g0, g1 = bags[b][0], bags[b + 1][0]
        out.append(dict(gen_list[g0:g1]))
    return out


def in_range(z, gen, value):
    if gen not in z:
        return True
    lo, hi = z[gen] & 0xFF, z[gen] >> 8
    return lo <= value <= hi


def s16(v):
    return v - 65536 if v >= 32768 else v


def main():
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        print("baixando", URL, flush=True)
        with urllib.request.urlopen(URL) as r:
            data = r.read()
    if data[:4] != b"RIFF" or data[8:12] != b"sfbk":
        sys.exit("arquivo não é uma SoundFont")
    (smpl_off, smpl_size), p = parse(data)
    phdr = records(p["phdr"], 38, "<20sHHHIII")
    pbag = records(p["pbag"], 4, "<HH")
    pgen = gens(p["pgen"])
    inst = records(p["inst"], 22, "<20sH")
    ibag = records(p["ibag"], 4, "<HH")
    igen = gens(p["igen"])
    shdr = records(p["shdr"], 46, "<20sIIIIIBbHH")
    cache = {}

    def sample(idx):
        if idx not in cache:
            name, start, end, _, _, rate, _, _, _, stype = shdr[idx]
            if stype & 0x10:  # SF3: amostra comprimida em Ogg Vorbis
                raw = data[smpl_off + start:smpl_off + end]
                x, rate = sf.read(io.BytesIO(raw), dtype="float32")
            else:
                raw = data[smpl_off + start * 2:smpl_off + end * 2]
                x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768
            if x.ndim > 1:
                x = x.mean(axis=1)
            cache[idx] = (x, rate, shdr[idx])
        return cache[idx]

    def render(program, key):
        pre = next(i for i, h in enumerate(phdr[:-1]) if h[2] == 128 and h[1] == program)
        pzones = zones(pbag, pgen, phdr[pre][3], phdr[pre + 1][3])
        pglobal = pzones[0] if pzones and GEN_INSTRUMENT not in pzones[0] else {}
        layers = []
        for pz in pzones:
            if GEN_INSTRUMENT not in pz or not in_range(pz, GEN_KEYRANGE, key) or not in_range(pz, GEN_VELRANGE, VELOCITY):
                continue
            ii = pz[GEN_INSTRUMENT]
            izones = zones(ibag, igen, inst[ii][1], inst[ii + 1][1])
            iglobal = izones[0] if izones and GEN_SAMPLE not in izones[0] else {}
            for iz in izones:
                if GEN_SAMPLE not in iz or not in_range(iz, GEN_KEYRANGE, key) or not in_range(iz, GEN_VELRANGE, VELOCITY):
                    continue
                g = {**iglobal, **iz}
                x, rate, h = sample(g[GEN_SAMPLE])
                root = g.get(GEN_ROOT, 0xFFFF)
                root = h[6] if root == 0xFFFF or s16(root) < 0 else root
                scale = s16(g.get(GEN_SCALE, 100))
                cents = (key - root) * scale + s16(g.get(GEN_COARSE, 0)) * 100 + s16(g.get(GEN_FINE, 0)) + h[7]
                cents += s16({**pglobal, **pz}.get(GEN_COARSE, 0)) * 100 + s16({**pglobal, **pz}.get(GEN_FINE, 0))
                ratio = 2 ** (cents / 1200) * rate / SR
                n = int(min(len(x) / ratio, SR * MAX_SECONDS))
                y = np.interp(np.arange(n) * ratio, np.arange(len(x)), x)
                atten = (s16(g.get(GEN_ATTEN, 0)) + s16({**pglobal, **pz}.get(GEN_ATTEN, 0))) / 10
                layers.append(y * 10 ** (-atten / 20))
        if not layers:
            return None
        out = np.zeros(max(len(a) for a in layers))
        for a in layers:
            out[:len(a)] += a
        return out

    for kit, (program, fx) in KITS.items():
        folder = OUT / kit
        folder.mkdir(parents=True, exist_ok=True)
        for piece, key in {**NOTES, **OVERRIDES.get(kit, {})}.items():
            y = render(program, key)
            if y is None:
                print(f"  {kit}: sem som para a nota {key}")
                continue
            if fx == "lofi":
                y = lofi(y)
            k = min(len(y), int(SR * 0.01))
            y[-k:] *= np.linspace(1, 0, k)
            y = y / (np.max(np.abs(y)) or 1) * 0.95
            sf.write(folder / f"{piece}.wav", y.astype(np.float32), SR, subtype="PCM_16")
        print("kit", kit, "ok", flush=True)
    (OUT / "CREDITOS.txt").write_text(
        "Kits de bateria: MuseScore General (S. Christian Collins, baseado no FluidR3 de Frank Wen).\n"
        "Licença MIT. Fonte: " + URL + "\n", encoding="utf-8")


def lofi(y):
    spec = np.fft.rfft(np.concatenate([y, np.zeros(4096)]))
    f = np.fft.rfftfreq(len(y) + 4096, 1 / SR)
    y = np.fft.irfft(spec / np.sqrt(1 + (f / 5000) ** 4), len(y) + 4096)[:len(y)]
    y = np.repeat(y[::3], 3)[:len(y)]
    y = y / (np.max(np.abs(y)) or 1)
    return np.round(y * 127) / 127


if __name__ == "__main__":
    main()
