"""Motor de som mínimo: lê eventos PAD:<id>:<velocity> da serial e toca o som do pad.

Uso: python tools/engine.py [segundos]   (Ctrl+C para sair)
"""
import sys
import time

import numpy as np
import pygame
import serial
from serial.tools import list_ports

ARDUINO_VID = 0x2341
BAUD = 115200
SAMPLE_RATE = 44100


def find_port():
    for p in list_ports.comports():
        if p.vid == ARDUINO_VID:
            return p.device
    return None


def synth_snare():
    n = int(SAMPLE_RATE * 0.3)
    t = np.arange(n) / SAMPLE_RATE
    noise = np.random.default_rng(1).standard_normal(n) * np.exp(-t / 0.06)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.07)
    mix = 0.8 * noise + 0.6 * tone
    pcm = (mix / np.max(np.abs(mix)) * 0.9 * 32767).astype(np.int16)
    return np.ascontiguousarray(np.column_stack([pcm, pcm]))


def main():
    duration = float(sys.argv[1]) if len(sys.argv) > 1 else 120
    pygame.mixer.pre_init(SAMPLE_RATE, -16, 2, 256)
    pygame.mixer.init()
    pygame.mixer.set_num_channels(16)
    sounds = {0: pygame.sndarray.make_sound(synth_snare())}

    print(f"Motor de som ligado por {duration:.0f} s. Bata no pad.", flush=True)
    end = time.monotonic() + duration
    ser = None
    while time.monotonic() < end:
        if ser is None:
            port = find_port()
            if port is None:
                time.sleep(1)
                continue
            try:
                ser = serial.Serial(port, BAUD, timeout=0.2)
                print(f"Conectado em {port}", flush=True)
            except serial.SerialException:
                time.sleep(1)
                continue
        try:
            line = ser.readline().decode(errors="ignore").strip()
        except serial.SerialException:
            print("Desconectado. Reconectando...", flush=True)
            ser.close()
            ser = None
            continue
        if not line.startswith("PAD:"):
            continue
        _, pad, vel = line.split(":")
        sound = sounds.get(int(pad))
        if sound is None:
            continue
        channel = sound.play()
        if channel is not None:
            channel.set_volume((int(vel) / 127) ** 0.8)
        print(f"pad {pad} velocity {int(vel):>3}", flush=True)


if __name__ == "__main__":
    main()
