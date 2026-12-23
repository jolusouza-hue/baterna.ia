"""Kits de bateria gravados (MuseScore General, licença MIT), extraídos por tools/baixar_kits.py.

Cada kit é uma pasta em painel/sounds/kits com um WAV por peça:
0 Caixa, 1 Tom 1, 2 Tom 2, 3 Surdo, 4 Chimbal, 5 Crash, 6 Ride, 7 Bumbo, hh_open, hh_pedal.
O kit "padrao" (sons sintetizados antigos) fica no server.py.
"""
from pathlib import Path

import numpy as np
import soundfile as sf

FOLDER = Path(__file__).resolve().parent / "sounds" / "kits"
PIECES = (0, 1, 2, 3, 4, 5, 6, 7, "hh_open", "hh_pedal")

ALL = {
    "acustica": ("Acústica", "Bateria de estúdio padrão."),
    "rock": ("Rock", "Kit Power: bumbo e caixa fortes, com mais corpo."),
    "metal": ("Metal", "Kit Power com bumbo mais seco e caixa de sala."),
    "blues": ("Blues / sala", "Caixa e bumbo gravados com o som da sala."),
    "funk": ("Funk", "Caixa piccolo, aguda e seca."),
    "jazz": ("Jazz", "Kit de jazz: bumbo menor e caixa mais aberta."),
    "vassourinha": ("Vassourinha", "Caixa tocada com vassourinha (jazz, bossa)."),
    "eletronica": ("Eletrônica", "Bateria eletrônica dos anos 80."),
    "808": ("808", "Máquina de ritmo TR-808 (hip hop, funk carioca, trap)."),
    "sertanejo": ("Sertanejo (palco)", "Som de DVD e arena: bumbo com estalo, caixa brilhante com eco de palco."),
    "lofi": ("Lo-fi", "Kit acústico abafado e granulado, como sample antigo."),
    "padrao": ("Sintetizado (antigo)", "O som gerado pelo painel antes dos kits gravados."),
}


def available():
    """Kits que existem no disco (mais o sintetizado, que sempre existe)."""
    return {k: v for k, v in ALL.items() if k == "padrao" or (FOLDER / k / "0.wav").exists()}


KITS = available()
BUILDERS = {}


def _loader(name):
    def load():
        out = {}
        for piece in PIECES:
            x, _ = sf.read(FOLDER / name / f"{piece}.wav", dtype="float32")
            out[piece] = np.asarray(x if x.ndim == 1 else x.mean(axis=1), dtype=np.float64)
        return out
    return load


for _name in KITS:
    if _name != "padrao":
        BUILDERS[_name] = _loader(_name)
