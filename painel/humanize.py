"""Som que varia a cada batida, como nos módulos de bateria profissionais.

Cada peça vira uma grade de versões:
- 3 camadas de força: batida fraca soa mais abafada, a forte mais brilhante (como um tambor de verdade);
- 4 alternâncias por camada (round robin): afinação e brilho mudam um pouquinho, então duas batidas
  seguidas nunca são idênticas (sem o efeito "metralhadora" nos rulos).
"""
import numpy as np

SR = 44100
LAYER_EDGES = (48, 92)       # velocity abaixo de 48 = fraca, abaixo de 92 = média, resto = forte
PITCH = (1.0, 0.989, 1.010, 0.996)   # ~ -19, +17 e -7 cents
# frequência de corte (Hz) do filtro em cada [camada][alternância]; None = sem filtro (som original)
CUTOFF = (
    (2300.0, 2000.0, 2700.0, 2500.0),
    (6000.0, 5200.0, 7000.0, 6500.0),
    (None, 15000.0, 11000.0, 18000.0),
)
VARIANTS = len(PITCH)


def layer_of(vel):
    return 0 if vel < LAYER_EDGES[0] else 1 if vel < LAYER_EDGES[1] else 2


def lowpass(y, fc):
    """Passa-baixa suave (2ª ordem) pelo espectro; o som começa no mesmo instante."""
    pad = 2048
    n = len(y) + pad
    spec = np.fft.rfft(y, n)
    f = np.fft.rfftfreq(n, 1 / SR)
    return np.fft.irfft(spec / np.sqrt(1 + (f / fc) ** 4), n)[:len(y)]


def repitch(y, ratio):
    if ratio == 1.0:
        return y
    n = int(len(y) / ratio)
    return np.interp(np.arange(n) * ratio, np.arange(len(y)), y)


def grid(mono):
    """Devolve [camada][alternância] = (som mono, nível relativo ao original)."""
    peak = float(np.max(np.abs(mono))) or 1.0
    out = []
    for layer in range(3):
        row = []
        for v in range(VARIANTS):
            y = repitch(mono, PITCH[v])
            fc = CUTOFF[layer][v]
            if fc:
                y = lowpass(y, fc)
            k = min(len(y), 441)              # 10 ms de fade no fim (o filtro pode deixar um degrau)
            y = y.copy()
            y[-k:] *= np.linspace(1, 0, k)
            row.append((y, min(1.0, float(np.max(np.abs(y))) / peak)))
        out.append(row)
    return out


class Picker:
    """Escolhe a alternância da vez, sem repetir a última de cada peça."""

    def __init__(self, seed=7):
        self.rng = np.random.default_rng(seed)
        self.last = {}

    def pick(self, key):
        choices = [v for v in range(VARIANTS) if v != self.last.get(key)]
        v = int(self.rng.choice(choices))
        self.last[key] = v
        return v
