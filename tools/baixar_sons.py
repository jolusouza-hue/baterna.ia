"""Baixa os instrumentos da banda (samples do FluidR3_GM, licença CC BY 3.0) para painel/sounds.

Fonte: https://github.com/gleitz/midi-js-soundfonts (FluidR3_GM, gerado de FluidR3_GM.sf2).
Cada instrumento vira um JSON {nota MIDI: mp3 em base64}, só com a faixa de notas que a banda usa.
Uso: .venv\\Scripts\\python.exe tools\\baixar_sons.py
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

PREFIX = "https://gleitz.github.io/midi-js-soundfonts/FluidR3_GM/"
OUT = Path(__file__).resolve().parent.parent / "painel" / "sounds"
# instrumento -> faixa de notas MIDI usada
INSTRUMENTS = {
    "electric_bass_finger": (24, 55),
    "electric_bass_pick": (24, 55),
    "distortion_guitar": (38, 76),
    "electric_guitar_muted": (38, 76),
    "electric_guitar_clean": (40, 84),
    "acoustic_guitar_nylon": (40, 84),
    "acoustic_guitar_steel": (40, 84),
    "electric_piano_1": (45, 84),
    "drawbar_organ": (45, 84),
    "string_ensemble_1": (45, 84),
    "brass_section": (45, 84),
    "acoustic_grand_piano": (36, 84),
    "electric_piano_2": (45, 84),
    "clavinet": (45, 84),
    "overdriven_guitar": (38, 76),
    "electric_guitar_jazz": (40, 84),
    "slap_bass_1": (24, 55),
    "synth_bass_1": (24, 55),
    "pad_2_warm": (45, 84),
    "choir_aahs": (45, 84),
}
PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
NOTE = re.compile(r'"([A-G])(b?)(-?\d)":\s*"data:audio/mp3;base64,([^"]+)"')


def midi_of(letter, flat, octave):
    return (int(octave) + 1) * 12 + PC[letter] - (1 if flat else 0)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for name, (lo, hi) in INSTRUMENTS.items():
        path = OUT / f"{name}.json"
        if path.exists():
            total += path.stat().st_size
            print(f"{name}: já baixado", flush=True)
            continue
        with urllib.request.urlopen(PREFIX + name + "-mp3.js", timeout=60) as r:
            text = r.read().decode("utf-8")
        notes = {}
        for letter, flat, octave, data in NOTE.findall(text):
            m = midi_of(letter, flat, octave)
            if lo <= m <= hi:
                notes[str(m)] = data
        if not notes:
            sys.exit(f"nenhuma nota encontrada em {name}")
        path.write_text(json.dumps(notes), encoding="utf-8")
        size = path.stat().st_size
        total += size
        print(f"{name}: {len(notes)} notas, {size / 1e6:.1f} MB", flush=True)
    (OUT / "CREDITOS.txt").write_text(
        "Samples dos instrumentos: FluidR3_GM (Frank Wen), via github.com/gleitz/midi-js-soundfonts.\n"
        "Licença Creative Commons Atribuição 3.0: https://creativecommons.org/licenses/by/3.0/\n",
        encoding="utf-8")
    print(f"total: {total / 1e6:.1f} MB em {OUT}")


if __name__ == "__main__":
    main()
