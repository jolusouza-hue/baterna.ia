"""Captura batidas do firmware de diagnóstico e salva CSV + gráfico em capturas/.

Uso: python tools/capture.py [numero_de_capturas]
"""
import csv
import sys
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import serial
from serial.tools import list_ports

ARDUINO_VID = 0x2341
BAUD = 115200
TRIG_DELTA = 30
OUT_DIR = Path(__file__).resolve().parent.parent / "capturas"


def find_port():
    for p in list_ports.comports():
        if p.vid == ARDUINO_VID:
            return p.device
    sys.exit("Leonardo não encontrado. Confira o cabo USB.")


def read_capture(ser):
    while True:
        line = ser.readline().decode(errors="ignore").strip()
        if not line.startswith("S,"):
            continue
        _, _t0, dt, _n, pre, baseline = line.split(",")
        values = ser.readline().decode(errors="ignore").strip().split(",")
        return int(dt), int(pre), int(baseline), [int(v) for v in values if v]


def count_triggers(values, level):
    count, armed = 0, True
    for v in values:
        if armed and v >= level:
            count += 1
            armed = False
        elif not armed and v < level:
            armed = True
    return count


def save(index, dt_us, pre, baseline, values):
    OUT_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = OUT_DIR / f"captura_{stamp}_{index}"
    times_ms = [(i - pre) * dt_us / 1000 for i in range(len(values))]

    with open(base.with_suffix(".csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["amostra", "tempo_us", "valor"])
        for i, v in enumerate(values):
            w.writerow([i, (i - pre) * dt_us, v])

    plt.figure(figsize=(10, 4))
    plt.plot(times_ms, values, linewidth=1)
    plt.axhline(baseline, color="gray", linestyle=":", linewidth=0.8)
    plt.axhline(baseline + TRIG_DELTA, color="red", linestyle="--", linewidth=0.8)
    plt.xlabel("tempo desde o gatilho (ms)")
    plt.ylabel("ADC (0..1023)")
    plt.title(base.name)
    plt.tight_layout()
    plt.savefig(base.with_suffix(".png"), dpi=110)
    plt.close()
    return base


def main():
    total = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    port = find_port()
    print(f"Porta: {port}. Bata no pad {total} vez(es)...")
    with serial.Serial(port, BAUD, timeout=1) as ser:
        for i in range(1, total + 1):
            dt_us, pre, baseline, values = read_capture(ser)
            level = baseline + TRIG_DELTA
            peak = max(values)
            peak_ms = (values.index(peak) - pre) * dt_us / 1000
            triggers = count_triggers(values, level)
            base = save(i, dt_us, pre, baseline, values)
            print(f"{i}: repouso={baseline} pico={peak} em {peak_ms:.1f} ms | cruzamentos do gatilho={triggers} | {base.name}")


if __name__ == "__main__":
    main()
