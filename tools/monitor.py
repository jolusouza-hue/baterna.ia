"""Mostra os eventos PAD:<id>:<velocity> com o intervalo entre batidas.

Uso: python tools/monitor.py [segundos]
"""
import sys
import time

import serial
from serial.tools import list_ports

ARDUINO_VID = 0x2341
BAUD = 115200


def find_port():
    for p in list_ports.comports():
        if p.vid == ARDUINO_VID:
            return p.device
    sys.exit("Leonardo não encontrado. Confira o cabo USB.")


def main():
    duration = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    port = find_port()
    print(f"Porta: {port}. Escutando {duration:.0f} s...")
    last, count = None, 0
    end = time.monotonic() + duration
    with serial.Serial(port, BAUD, timeout=0.2) as ser:
        while time.monotonic() < end:
            line = ser.readline().decode(errors="ignore").strip()
            if not line.startswith("PAD:"):
                continue
            now = time.monotonic()
            _, pad, vel = line.split(":")
            gap = "" if last is None else f"  (+{(now - last) * 1000:.0f} ms)"
            count += 1
            print(f"{count:3d}  pad {pad}  velocity {vel:>3}{gap}")
            last = now
    print(f"Total: {count} batida(s).")


if __name__ == "__main__":
    main()
