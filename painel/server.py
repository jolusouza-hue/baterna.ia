"""Painel local: lê a serial, toca os sons e serve a interface web.

Uso: python painel/server.py   (abre em http://127.0.0.1:8765, Ctrl+C para sair)
"""
import json
import os
import subprocess
import sys
import urllib.parse
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pygame
import serial
from serial.tools import list_ports

import diag
import humanize
import kits

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT.parent / "config.json"
ARDUINO_VID = 0x2341
BAUD = 115200
SAMPLE_RATE = 44100
HTTP_PORT = int(os.environ.get("BATERNA_PORT", 8765))   # outra porta: $env:BATERNA_PORT=8775
MONITOR_PORT = HTTP_PORT + 1   # monitor serial (só os sinais e as batidas), como o da IDE do Arduino
NUM_PADS = 8
UPLOADS = ROOT / "uploads"
CATALOG_DIR = ROOT / "sounds" / "catalogo"
SUAS_DIR = ROOT / "sounds" / "suas"
MAX_AUDIO = 80 * 1024 * 1024
AUDIO_TYPES = (".mp3", ".wav", ".flac", ".ogg", ".m4a")
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
MAX_IMAGE = 15 * 1024 * 1024

PAD_KEYS = ("en", "thr", "peak", "mask", "decay", "max", "vel", "inv", "vol", "con", "rel")
ANALOG_KEYS = ("thr", "peak", "mask", "decay", "max")
SOUND_KEYS = ("vol", "con")  # só o servidor usa (volume e contraste do som); não vão para o Arduino
KICK_KEYS = ("vel", "mask", "inv", "rel")
KICK_PAD = 7
HIHAT_PAD = 4
# qual entrada analógica (A0..A6) cada peça lê: Caixa, Tom 1, Tom 2, Surdo, Chimbal, Crash, Ride
DEFAULT_PINS = [3, 5, 9, 8, 2, 0, 7]   # Caixa A3, Tom 1 A5, Tom 2 A9, Surdo A8, Chimbal A2, Crash A0, Ride A7 (gabarito v2)
GLOBAL_DEFAULTS = {"master": 0.8, "gamma": 0.8, "sens": 100, "gain": 0, "fast": 0, "rise": 8, "late": 0, "latek": 300, "xtalk": 35, "xwin": 40, "xhold": 3, "ref": -1,
                   "studio": 0, "reverb": 30, "room": 50, "ambvol": 30, "bass": 0, "treble": 0, "hhinv": 0, "hhopen": 0, "vary": 1,
                   "hpf": 0, "auto": 2.0, "midi": 1}
FIRMWARE_GLOBALS = ("xtalk", "xwin", "xhold", "ref", "gain", "fast", "rise", "late", "latek",
                    "hpf", "auto", "midi", "hhinv", "hhopen")
STUDIO_KEYS = ("studio", "reverb", "room", "ambvol", "bass", "treble")
AMBIENTS = ("none", "sala", "chuva", "vinil", "drone")


def default_pad(index):
    if index == KICK_PAD:
        return {"en": 1, "vel": 100, "mask": 40, "inv": 0, "rel": 20, "vol": 100, "con": 100}
    return {"en": 1 if index == 0 else 0, "thr": 40, "peak": 4000, "mask": 20, "decay": 5, "max": 900,
            "vol": 100, "con": 100}


lock = threading.Lock()
cfg = {"pads": [default_pad(i) for i in range(NUM_PADS)], "kitmap": {}, "pins": list(DEFAULT_PINS),
       "kickpins": [6, 2], "hhpins": [8, 10],   # pinos digitais dos pedais [pino, referência] (Detectar pedais)
       "ambient": "sala", "kit": "acustica" if "acustica" in kits.KITS else "padrao", "xm": {}, "xk": {},
       **GLOBAL_DEFAULTS}
status = {"connected": False, "port": None}
clients = []
ser = None
sounds = {}
dry = {}
studio_lock = threading.Lock()
ambient_cache = {}
ambient_now = {"kind": None}
power = {"on": True}
diary = diag.Diary()   # caixa-preta do sinal (últimos 10 min de batidas e níveis)


def valid_pins(pins):
    """Cada peça numa entrada diferente, entre A0 e A11 (A6-A11 = pinos 4, 6, 8, 9, 10 e 12 do Leonardo)."""
    try:
        v = [int(n) for n in pins]
        return len(v) == 7 and len(set(v)) == 7 and all(0 <= n <= 11 for n in v)
    except (TypeError, ValueError):
        return False


def swap_parts(i, j):
    """O pad físico ligado na entrada da peça i passa a tocar a peça j (e vice-versa).
    Tudo que é do pad físico (ligado, limiar, janela, máximo, regras de interferência) vai junto com ele;
    só o som (volume e contraste) fica com a peça."""
    cfg["pins"][i], cfg["pins"][j] = cfg["pins"][j], cfg["pins"][i]
    a, b = cfg["pads"][i], cfg["pads"][j]
    for key in ("en",) + ANALOG_KEYS:
        if key in a or key in b:
            a[key], b[key] = b.get(key, a.get(key)), a.get(key, b.get(key))
    swap = lambda n: j if n == i else i if n == j else n
    cfg["xm"] = {f"{swap(int(src))}:{swap(int(dst))}": pct for src, dst, pct in
                 ((*k.split(":"), v) for k, v in cfg["xm"].items())}
    cfg["xk"] = {str(swap(int(k))): v for k, v in cfg["xk"].items()}


def valid_pair(v):
    try:
        return len(v) == 2 and all(0 <= int(n) <= 13 for n in v) and int(v[0]) != int(v[1])
    except (TypeError, ValueError):
        return False


def load_config():
    if not CONFIG_PATH.exists():
        return
    saved = json.loads(CONFIG_PATH.read_text())
    for key in GLOBAL_DEFAULTS:
        if key in saved:
            cfg[key] = saved[key]
    cfg["kitmap"] = saved.get("kitmap", {})
    if valid_pins(saved.get("pins")):
        cfg["pins"] = [int(n) for n in saved["pins"]]
    for key in ("kickpins", "hhpins"):
        if valid_pair(saved.get(key)):
            cfg[key] = [int(n) for n in saved[key]]
    cfg["xm"] = saved.get("xm", {})
    cfg["xk"] = saved.get("xk", {})
    if saved.get("ambient") in AMBIENTS:
        cfg["ambient"] = saved["ambient"]
    if saved.get("kit") in kits.KITS:
        cfg["kit"] = saved["kit"]
    if "pads" in saved:
        for i, pad in enumerate(saved["pads"][:NUM_PADS]):
            cfg["pads"][i].update({k: v for k, v in pad.items() if k in PAD_KEYS})
    else:
        cfg["pads"][0].update({k: v for k, v in saved.items() if k in PAD_KEYS})


def fw_value(i, key):
    """Valor que vai para o Arduino: o limiar de cada pad é multiplicado pelo limiar geral (sens, em %).
    A amplitude máxima fica sempre um pouco acima desse limiar; se ficar abaixo, toda batida vira 127."""
    value = cfg["pads"][i][key]
    if key == "thr":
        value = max(5, min(600, round(value * cfg["sens"] / 100)))
    elif key == "max":
        value = min(1023, max(value, fw_value(i, "thr") + 15))
    return int(value)


def fw_global(key):
    """Valor global que vai para o Arduino (o limiar automático vai em décimos: 2,5x = 25)."""
    return int(round(float(cfg[key]) * 10)) if key == "auto" else int(cfg[key])


def push_thresholds():
    for i in range(NUM_PADS):
        if i != KICK_PAD:
            send_cmd(f"SET {i} thr {fw_value(i, 'thr')}")
            send_cmd(f"SET {i} max {fw_value(i, 'max')}")


def rescale_for_gain(factor):
    """Com o ganho 2x o mesmo sinal vale o dobro: limiar, amplitude máxima e regras do bumbo acompanham."""
    for i, pad in enumerate(cfg["pads"]):
        if i == KICK_PAD:
            continue
        pad["thr"] = max(5, min(300, round(pad["thr"] * factor)))
        pad["max"] = max(20, min(1023, round(pad["max"] * factor)))
        for key in ("thr", "max"):
            send_cmd(f"SET {i} {key} {fw_value(i, key)}")
            time.sleep(0.03)
    for pad, amp in cfg["xk"].items():
        cfg["xk"][pad] = max(1, min(1023, round(amp * factor)))
        send_cmd(f"SET kick {pad} {cfg['xk'][pad]}")
        time.sleep(0.03)


def save_config():
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2))


def process_sua(path):
    """Roda tools/suas_musicas.py com o arquivo enviado e avisa o painel de cada etapa."""
    import subprocess
    py = ROOT.parent / ".venv" / "Scripts" / "python.exe"
    tool = ROOT.parent / "tools" / "suas_musicas.py"
    broadcast({"type": "suas", "step": "separando", "name": path.stem})
    proc = subprocess.Popen([str(py if py.exists() else "python"), str(tool), str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="ignore", cwd=str(ROOT.parent))
    done = None
    for line in proc.stdout:
        if line.startswith("ETAPA:"):
            broadcast({"type": "suas", "step": line[6:].strip(), "name": path.stem})
        elif line.startswith("PRONTO:"):
            done = line[7:].strip()
    proc.wait()
    if done:
        # foto do artista, capa e álbum (Deezer) só das músicas que ainda não têm
        broadcast({"type": "suas", "step": "capa", "name": path.stem})
        try:
            subprocess.run([str(py if py.exists() else "python"), str(ROOT.parent / "tools" / "capas.py")], cwd=str(ROOT.parent),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
        except (subprocess.SubprocessError, OSError):
            pass
    broadcast({"type": "suas", "step": "pronto" if done else "erro", "id": done, "name": path.stem})


def rename_sua(sid, title, artist, photos):
    """Troca o nome e o artista de uma das Suas músicas (o id fica: favoritas e recordes continuam valendo).
    Com photos=True busca de novo a foto do artista e a capa com o nome novo; se não achar, mantém as antigas."""
    import shutil
    import subprocess
    lib_p = SUAS_DIR / "suas.json"
    lib = json.loads(lib_p.read_text(encoding="utf-8"))
    item = next((c for c in lib if c["id"] == sid), None)
    if item is None:
        return None
    item["title"], item["artist"] = title, artist
    if photos:
        folder = SUAS_DIR / sid
        keep = {k: item.pop(k) for k in ("album", "year") if k in item}
        backup = {}
        for f in ("artista.jpg", "capa.jpg"):
            if (folder / f).exists():
                backup[f] = folder / (f + ".bak")
                shutil.move(str(folder / f), str(backup[f]))
        lib_p.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")
        py = ROOT.parent / ".venv" / "Scripts" / "python.exe"
        try:
            subprocess.run([str(py if py.exists() else "python"), str(ROOT.parent / "tools" / "capas.py")], cwd=str(ROOT.parent),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
        except (subprocess.SubprocessError, OSError):
            pass
        lib = json.loads(lib_p.read_text(encoding="utf-8"))
        item = next(c for c in lib if c["id"] == sid)
        found = (folder / "artista.jpg").exists() and item.get("album")
        for f, b in backup.items():
            if found:
                b.unlink(missing_ok=True)
            else:
                shutil.move(str(b), str(folder / f))
        if not found:
            item.update(keep)
        item["photos"] = "novas" if found else "mantidas"
    out = dict(item)
    item.pop("photos", None)
    lib_p.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")
    return out


def process_link(url):
    """Baixa o áudio de um link (YouTube e outros sites que o yt-dlp aceita) em MP3 e manda para o mesmo caminho
    de um arquivo enviado: separa a bateria, cria as notas e busca a foto e a capa."""
    import re
    import shutil
    try:   # usa os certificados do Windows (o Python sozinho não confia na cadeia HTTPS desta máquina)
        import truststore
        truststore.inject_into_ssl()
    except ImportError:
        pass
    import yt_dlp
    dest = SUAS_DIR / "upload"
    dest.mkdir(parents=True, exist_ok=True)
    broadcast({"type": "suas", "step": "lendo", "name": "link"})
    base = {"quiet": True, "no_warnings": True, "noplaylist": True}
    ff = shutil.which("ffmpeg")
    if ff:
        base["ffmpeg_location"] = str(Path(ff).parent)
    try:
        with yt_dlp.YoutubeDL(base) as ydl:
            info = ydl.extract_info(url, download=False)
        if info.get("_type") == "playlist" and info.get("entries"):
            info = next(e for e in info["entries"] if e)
        if (info.get("duration") or 0) > 15 * 60:
            broadcast({"type": "suas", "step": "erro", "name": info.get("title", "link"), "msg": "música com mais de 15 minutos"})
            return
        # nome "Artista - Música": usa os campos de música quando o site tem (YouTube Music), senão o título do vídeo
        artist, track = info.get("artist") or info.get("creator"), info.get("track")
        name = f"{artist.split(',')[0].strip()} - {track}" if artist and track else (info.get("title") or "musica")
        name = re.sub(r'[\\/:*?"<>|%]', "", name).strip()[:120] or "musica"
        last = {"pct": -10}

        def hook(d):
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                pct = int(d.get("downloaded_bytes", 0) * 100 / total) if total else 0
                if pct - last["pct"] >= 5:
                    last["pct"] = pct
                    broadcast({"type": "suas", "step": "baixando", "pct": pct, "name": name})
            elif d.get("status") == "finished":
                broadcast({"type": "suas", "step": "convertendo", "name": name})

        opts = {**base, "format": "bestaudio/best", "outtmpl": str(dest / (name + ".%(ext)s")), "progress_hooks": [hook],
                "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "0"}]}
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([info.get("webpage_url") or url])
    except Exception as e:   # link inválido, vídeo privado, sem internet...
        msg = str(e).replace("ERROR: ", "")[:160]
        broadcast({"type": "suas", "step": "erro", "name": "link", "msg": msg})
        return
    path = dest / (name + ".mp3")
    if not path.exists():
        broadcast({"type": "suas", "step": "erro", "name": name, "msg": "o MP3 não foi criado (confira o FFmpeg)"})
        return
    process_sua(path)


def broadcast(msg):
    for q in list(clients):
        q.put(msg)


def send_cmd(cmd):
    with lock:
        if ser is not None:
            try:
                ser.write((cmd + "\n").encode())
            except (serial.SerialException, OSError):
                pass


def push_config():
    send_cmd(f"SET pedalpins {cfg['kickpins'][0]} {cfg['kickpins'][1]}")
    send_cmd(f"SET hhpins {cfg['hhpins'][0]} {cfg['hhpins'][1]}")
    for i, n in enumerate(cfg["pins"]):
        send_cmd(f"SET {i} pin {n}")
        time.sleep(0.03)
    for i, pad in enumerate(cfg["pads"]):
        send_cmd(f"SET {i} en {int(pad['en'])}")
        for key in (KICK_KEYS if i == KICK_PAD else ANALOG_KEYS):
            time.sleep(0.03)
            send_cmd(f"SET {i} {key} {fw_value(i, key)}")
        time.sleep(0.03)
    for key in FIRMWARE_GLOBALS:
        send_cmd(f"SET {key} {fw_global(key)}")
        time.sleep(0.03)
    send_cmd("SET xm clear")
    for pair, pct in cfg["xm"].items():
        src, dst = pair.split(":")
        time.sleep(0.03)
        send_cmd(f"SET xm {int(src)} {int(dst)} {int(pct)}")
    send_cmd("SET kick clear")
    for pad, amp in cfg["xk"].items():
        time.sleep(0.03)
        send_cmd(f"SET kick {int(pad)} {int(amp)}")
    send_cmd("SET live 1")


def to_sound(mix):
    """Devolve o som "seco" (mono, pico 1). O Sound do pygame é montado em render_sounds()."""
    return mix / np.max(np.abs(mix))


def make_ir(room, seed):
    """Resposta ao impulso de uma sala: ruído que decai, com as primeiras reflexões."""
    length = 0.25 + room / 100 * 2.0
    n = int(SAMPLE_RATE * length)
    t = np.arange(n) / SAMPLE_RATE
    rng = np.random.default_rng(seed)
    noise = np.convolve(rng.standard_normal(n), np.ones(6) / 6, mode="same")
    ir = noise * np.exp(-t / (length / 3.2))
    peak = np.max(np.abs(ir))
    for ms, gain in ((11, 0.7), (17, 0.5), (23, 0.4)):
        ir[int(SAMPLE_RATE * ms / 1000 * (1 + 0.2 * rng.random()))] += gain * peak * 3
    return ir / np.sqrt(np.sum(ir ** 2))


def tone(mono):
    """Graves e agudos (em dB, -12 a +12): prateleiras suaves em ~180 Hz e ~4 kHz."""
    bass, treble = float(cfg.get("bass") or 0), float(cfg.get("treble") or 0)
    if not bass and not treble:
        return mono
    spec = np.fft.rfft(mono)
    f = np.fft.rfftfreq(len(mono), 1 / SAMPLE_RATE)
    low = 1 / (1 + (f / 180) ** 2)
    high = (f / 4000) ** 2 / (1 + (f / 4000) ** 2)
    curve = 10 ** ((bass * low + treble * high) / 20)
    return np.fft.irfft(spec * curve, len(mono))


def render_sound(mono, irs=None, level=1.0):
    mono = tone(mono)
    dry = mono / np.max(np.abs(mono))
    if cfg["studio"] and cfg["reverb"] > 0:
        mix = cfg["reverb"] / 100
        irs = irs or [make_ir(cfg["room"], 11), make_ir(cfg["room"], 12)]
        n = len(dry) + len(irs[0]) - 1
        size = 1 << (n - 1).bit_length()
        spec = np.fft.rfft(dry, size)
        dry_p = np.concatenate([dry, np.zeros(n - len(dry))])
        chans = [dry_p * (1 - 0.45 * mix) + np.fft.irfft(spec * np.fft.rfft(ir, size), size)[:n] * 5.0 * mix for ir in irs]
        stereo = np.column_stack(chans)
        stereo = stereo / np.max(np.abs(stereo))
        # o reverb espalha a energia na cauda; devolve o volume médio do som seco e segura os picos
        gain = min(3.0, np.sqrt(np.mean(dry ** 2)) / np.sqrt(np.mean(stereo ** 2)))
        stereo = np.tanh(stereo * gain)
    else:
        stereo = np.column_stack([dry, dry])
    stereo = stereo / np.max(np.abs(stereo))
    # volume geral acima de 100%: o pico já está no máximo, então o reforço vem de saturação suave
    # (sobe o volume médio sem estourar)
    drive = max(1.0, float(cfg["master"]))
    if drive > 1:
        stereo = np.tanh(stereo * drive) / np.tanh(drive)
    stereo = stereo * 0.9 * level
    return pygame.sndarray.make_sound(np.ascontiguousarray((stereo * 32767).astype(np.int16)))


def render_sounds():
    """Monta, para cada peça, a grade [camada de força][alternância] de sons prontos (ver humanize.py)."""
    with studio_lock:
        irs = [make_ir(cfg["room"], 11), make_ir(cfg["room"], 12)] if cfg["studio"] and cfg["reverb"] > 0 else None
        for pad, mono in list(dry.items()):
            sounds[pad] = [[render_sound(y, irs, level) for y, level in row] for row in humanize.grid(mono)]
        _snd_stats.clear()


picker = humanize.Picker()


def ambient_array(kind):
    """Loop de 8 s, gerado por FFT (periódico, então emenda sem estalo)."""
    n = SAMPLE_RATE * 8
    freqs = np.fft.rfftfreq(n, 1 / SAMPLE_RATE)

    def shaped(low, high, tilt, seed):
        spec = np.fft.rfft(np.random.default_rng(seed).standard_normal(n))
        shape = ((freqs >= low) & (freqs <= high)) * np.maximum(freqs, 20) ** tilt
        out = np.fft.irfft(spec * shape, n)
        return out / np.max(np.abs(out))

    def drops(seed, rate, decay):
        rng = np.random.default_rng(seed)
        imp = np.zeros(n)
        imp[rng.integers(0, n, int(rate * 8))] = rng.uniform(0.3, 1.0, int(rate * 8))
        t = np.arange(int(SAMPLE_RATE * decay * 6)) / SAMPLE_RATE
        kernel = rng.standard_normal(len(t)) * np.exp(-t / decay)
        out = np.fft.irfft(np.fft.rfft(imp) * np.fft.rfft(kernel, n), n)
        return out / np.max(np.abs(out))

    if kind == "sala":
        chans = [0.5 * shaped(40, 1800, -0.5, 31), 0.5 * shaped(40, 1800, -0.5, 32)]
    elif kind == "chuva":
        chans = [0.55 * shaped(900, 12000, -0.2, 33) + 0.35 * drops(41, 70, 0.008),
                 0.55 * shaped(900, 12000, -0.2, 34) + 0.35 * drops(42, 70, 0.008)]
    elif kind == "vinil":
        chans = [0.12 * shaped(2000, 9000, 0.0, 35) + 0.5 * drops(43, 16, 0.002) + 0.1 * shaped(20, 70, 0.0, 36),
                 0.12 * shaped(2000, 9000, 0.0, 37) + 0.5 * drops(44, 16, 0.002) + 0.1 * shaped(20, 70, 0.0, 38)]
    else:  # drone: acorde suave (frequências com número inteiro de ciclos em 8 s)
        t = np.arange(n) / SAMPLE_RATE
        lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.25 * t)
        chans = []
        for detune in (0.0, 0.125):
            wave = sum(a * np.sin(2 * np.pi * (round(f * 8) / 8 + detune) * t)
                       for f, a in ((110.0, 1.0), (164.81, 0.7), (220.0, 0.5), (277.18, 0.35), (329.63, 0.25)))
            chans.append(wave * lfo)
    stereo = np.column_stack(chans)
    stereo = stereo / np.max(np.abs(stereo)) * 0.8
    return pygame.sndarray.make_sound(np.ascontiguousarray((stereo * 32767).astype(np.int16)))


def update_ambient():
    channel = pygame.mixer.Channel(0)
    kind = cfg["ambient"]
    if not cfg["studio"] or kind == "none":
        channel.stop()
        ambient_now["kind"] = None
        return
    if kind not in ambient_cache:
        ambient_cache[kind] = ambient_array(kind)
    if ambient_now["kind"] != kind or not channel.get_busy():
        channel.stop()
        channel.play(ambient_cache[kind], loops=-1)
        ambient_now["kind"] = kind
    channel.set_volume(cfg["ambvol"] / 100 * 0.6)


_render_job = {"busy": False, "again": False}
_render_lock = threading.Lock()


def render_later():
    """Remonta os sons numa thread (leva uns segundos). Se pedirem de novo no meio, remonta mais uma vez no fim
    com o valor mais novo, sem enfileirar uma remontagem por movimento do controle."""
    with _render_lock:
        if _render_job["busy"]:
            _render_job["again"] = True
            return
        _render_job["busy"] = True

    def run():
        while True:
            _render_job["again"] = False
            try:
                render_sounds()
            except Exception as e:   # noqa: BLE001 — não pode derrubar o servidor
                print("render:", e)
            with _render_lock:
                if not _render_job["again"]:
                    _render_job["busy"] = False
                    return

    threading.Thread(target=run, daemon=True).start()


def apply_studio(key):
    if key in ("studio", "reverb", "room", "bass", "treble"):
        render_later()
    if key in ("studio", "ambient", "ambvol"):
        update_ambient()


# presets: fotos nomeadas da configuração (pads, mestre, crosstalk e modo estúdio)
PRESETS_PATH = ROOT.parent / "presets.json"
# progresso da trilha de estudo (estrelas e recordes de cada lição)
PROGRESS_PATH = ROOT.parent / "progress.json"
PRESET_GLOBALS = ("master", "gamma", "sens", "xtalk", "xwin", "xhold", "studio", "reverb", "room", "ambvol", "ambient", "kit")


def load_presets():
    return json.loads(PRESETS_PATH.read_text(encoding="utf-8")) if PRESETS_PATH.exists() else {}


def save_presets(presets):
    PRESETS_PATH.write_text(json.dumps(presets, indent=2, ensure_ascii=False), encoding="utf-8")


def snapshot():
    return {"pads": [dict(p) for p in cfg["pads"]], **{k: cfg[k] for k in PRESET_GLOBALS},
            "saved": time.strftime("%Y-%m-%d %H:%M")}


def apply_snapshot(snap):
    for i, pad in enumerate(snap.get("pads", [])[:NUM_PADS]):
        cfg["pads"][i].update({k: v for k, v in pad.items() if k in PAD_KEYS})
    for key in PRESET_GLOBALS:
        if key in snap and (key != "ambient" or snap[key] in AMBIENTS) and (key != "kit" or snap[key] in kits.KITS):
            cfg[key] = snap[key]
    save_config()
    threading.Thread(target=push_config, daemon=True).start()
    load_kit(cfg["kit"])
    render_sounds()
    update_ambient()
    broadcast({"type": "cfg", "cfg": cfg})


def build_kit(name):
    if name in kits.BUILDERS:
        return kits.BUILDERS[name]()
    return {0: synth_snare(), 1: synth_tom(190), 2: synth_tom(140), 3: synth_tom(95),
            4: synth_hat(), 5: synth_crash(), 6: synth_ride(), 7: synth_kick(),
            "hh_open": synth_hat_open(), "hh_pedal": synth_hat_pedal()}


def load_kit(name):
    """Troca os sons secos pelos do kit escolhido (não renderiza o estúdio; chame render_sounds depois)."""
    new = build_kit(name)
    with studio_lock:
        dry.update(new)


def switch_kit(name):
    load_kit(name)
    render_sounds()
    broadcast({"type": "cfg", "cfg": cfg})


def time_axis(seconds):
    n = int(SAMPLE_RATE * seconds)
    return n, np.arange(n) / SAMPLE_RATE


def hp_noise(n, seed):
    x = np.random.default_rng(seed).standard_normal(n)
    return x - np.concatenate(([0.0], x[:-1]))


def synth_snare():
    n, t = time_axis(0.3)
    noise = np.random.default_rng(1).standard_normal(n) * np.exp(-t / 0.06)
    tone = np.sin(2 * np.pi * 190 * t) * np.exp(-t / 0.07)
    return to_sound(0.8 * noise + 0.6 * tone)


def synth_tom(freq):
    n, t = time_axis(0.5)
    phase = 2 * np.pi * np.cumsum(freq * (1 + 0.5 * np.exp(-t / 0.03))) / SAMPLE_RATE
    click = np.random.default_rng(2).standard_normal(n) * np.exp(-t / 0.005)
    return to_sound(np.sin(phase) * np.exp(-t / 0.13) + 0.3 * click)


def synth_kick():
    n, t = time_axis(0.4)
    phase = 2 * np.pi * np.cumsum(45 + 110 * np.exp(-t / 0.035)) / SAMPLE_RATE
    click = np.random.default_rng(6).standard_normal(n) * np.exp(-t / 0.004) * 0.25
    return to_sound(np.sin(phase) * np.exp(-t / 0.16) + click)


def synth_hat():
    n, t = time_axis(0.12)
    return to_sound(hp_noise(n, 3) * np.exp(-t / 0.025))


def synth_hat_open():
    n, t = time_axis(0.9)
    return to_sound(hp_noise(n, 7) * np.exp(-t / 0.22))


def synth_hat_pedal():
    n, t = time_axis(0.08)
    noise = np.random.default_rng(8).standard_normal(n)
    body = noise - np.concatenate(([0.0], noise[:-1])) * 0.6
    return to_sound(0.6 * body * np.exp(-t / 0.012))


def synth_crash():
    n, t = time_axis(1.6)
    return to_sound(hp_noise(n, 4) * np.exp(-t / 0.4))


def synth_ride():
    n, t = time_axis(1.0)
    bell = (np.sin(2 * np.pi * 800 * t) + np.sin(2 * np.pi * 1210 * t)) * np.exp(-t / 0.3)
    return to_sound(0.5 * hp_noise(n, 5) * np.exp(-t / 0.25) + 0.4 * bell)


# Pedal do chimbal: só passa a valer depois da primeira pisada (sem pedal ligado, o pino lê "solto").
hihat = {"used": False, "closed": True, "chan": None, "snd": None, "raw": None, "auto": False, "shut": False}
# "auto": durante uma música, o painel abre e fecha o chimbal sozinho conforme a gravação original
# "shut": durante uma música com o chimbal "sempre fechado", fica fechado mesmo com o pedal solto


def hh_choke(ms):
    """Abafa o chimbal aberto. Só mexe no canal se ele AINDA estiver tocando o chimbal aberto: o pygame
    reaproveita canais, e antes isto cortava a caixa/crash que tivesse pegado o mesmo canal depois."""
    chan, snd = hihat["chan"], hihat["snd"]
    if chan is not None and snd is not None and chan.get_busy() and chan.get_sound() is snd:
        chan.fadeout(ms)


def hihat_update(raw):
    """raw = True quando o pino 8 está ligado ao 9 (contato fechado); hhinv inverte para pedal normalmente fechado."""
    hihat["raw"] = raw
    closed = raw != bool(cfg.get("hhinv"))
    if closed and not hihat["closed"] and power["on"]:
        hh_choke(110)   # pedal fechando: o som morre rápido, mas não seco
        if hihat["used"]:
            play(HIHAT_PAD, 70, "hh_pedal")
    if closed:
        hihat["used"] = True
    hihat["closed"] = closed
    broadcast({"type": "hh", "closed": closed, "used": hihat["used"]})


from collections import deque
VOICES = {}   # sons de cada peça ainda tocando: [(canal, som)], do mais antigo ao mais novo
# quantas vezes cada peça soa ao mesmo tempo e em quanto tempo a mais antiga some quando passa disso:
# prato acumula o som (não corta: some devagar), tambor abafa a batida anterior; o chimbal só abafa de vez no pedal
CYMBALS = (5, 6)
def voice_limit(group):
    if group == "hh":
        return 3, 150   # chimbal aberto continua soando na batida seguinte; quem abafa é o pedal fechando (hh_choke)
    return (8, 300) if group in CYMBALS else (4, 100)
PLAYLOG = deque(maxlen=400)   # últimas batidas tocadas: o que soou, em que volume e em que canal (diagnóstico)
_snd_stats = {}


def snd_stats(sound):
    """Pico (0-1) e duração (s) de um som pronto; guardado por objeto."""
    k = id(sound)
    if k not in _snd_stats:
        a = pygame.sndarray.array(sound).astype(np.float32) / 32767
        _snd_stats[k] = (round(float(np.max(np.abs(a))), 3), round(len(a) / SAMPLE_RATE, 2))
    return _snd_stats[k]


def play(pad, vel, key=None):
    if key is None and pad == HIHAT_PAD and not hihat["shut"] and (cfg.get("hhopen") or hihat["auto"] or (hihat["used"] and not hihat["closed"])):
        key = "hh_open"
    name = pad if key is None else key
    versions = sounds.get(name)
    if versions is None:
        return
    if cfg.get("vary", 1):
        sound = versions[humanize.layer_of(vel)][picker.pick(name)]
    else:
        sound = versions[2][0]   # sempre a mesma gravação, sem filtro
    busy = sum(pygame.mixer.Channel(i).get_busy() for i in range(pygame.mixer.get_num_channels()))
    # o chimbal é um prato só: batida nova (fechado, aberto ou pedal) corta a anterior. As outras peças
    # pratos soam até 8 vezes juntas e os tambores até 4 (ver voice_limit). Sem limite os sons longos acabavam os canais.
    group = "hh" if pad == HIHAT_PAD else pad
    alive = [(c, sd) for c, sd in VOICES.get(group, []) if c.get_busy() and c.get_sound() is sd]
    voices, fade_ms = voice_limit(group)
    while len(alive) > voices - 1:
        c, sd = alive.pop(0)
        c.fadeout(fade_ms)
    channel = sound.play()
    stolen = channel is None
    if channel is None:   # todos os canais ocupados: rouba o que toca há mais tempo, mas a batida nova sempre soa
        channel = pygame.mixer.find_channel(True)
        if channel is not None:
            channel.play(sound)
    if key == "hh_open":
        hihat["chan"], hihat["snd"] = channel, sound
    if channel is not None:
        alive.append((channel, sound))
    VOICES[group] = alive
    if channel is not None:
        p = cfg["pads"][pad]
        # contraste multiplica a curva geral: maior = batida fraca bem mais baixa que a forte
        curve = cfg["gamma"] * p.get("con", 100) / 100
        channel.set_volume(min(1.0, (vel / 127) ** curve * p.get("vol", 100) / 100 * min(1.0, cfg["master"])))
    if REC["on"] and channel is not None:
        REC["ev"].append((time.time(), sound, channel.get_volume(), group))
    pk, dur = snd_stats(sound)
    PLAYLOG.append({"t": round(time.time(), 3), "pad": pad, "vel": vel, "key": key, "layer": humanize.layer_of(vel),
                    "vol": round(channel.get_volume(), 3) if channel is not None else None, "peak": pk, "dur": dur,
                    "busy": busy, "stolen": stolen, "ok": channel is not None})


# ---------- gravação (botão ● Gravar da tela cheia) ----------
# O servidor anota cada batida (o som exato que tocou e o volume); o navegador grava a música que estava tocando.
# No fim saem dois arquivos na pasta gravacoes/<data>/: bateria.wav e musica_e_bateria.wav.
REC_DIR = ROOT.parent / "gravacoes"
REC = {"on": False, "t0": 0.0, "ev": []}


def rec_drums(dur, shift, events=None):
    """Monta a trilha da bateria com os sons exatos que tocaram. Cada batida vai para (t*1000 + shift) ms:
    o navegador manda shift já descontando o atraso do pad até o painel (o mesmo que o placar usa no CEDO/TARDE)."""
    n = int(dur * SAMPLE_RATE) + 2 * SAMPLE_RATE
    out = np.zeros((n, 2), np.float32)
    ev = sorted(REC["ev"] if events is None else events, key=lambda e: e[0])
    end = 0
    for i, (t, snd, vol, group) in enumerate(ev):
        a = pygame.sndarray.array(snd).astype(np.float32) / 32768.0
        if a.ndim == 1:
            a = np.column_stack([a, a])
        if group == "hh":   # chimbal: a batida seguinte corta a anterior (como no som ao vivo)
            nxt = next((e[0] for e in ev[i + 1:] if e[3] == "hh"), None)
            if nxt is not None:
                keep = max(1, int((nxt - t) * SAMPLE_RATE))
                if keep < len(a):
                    a = a[:keep].copy()
                    f = min(len(a), 441)
                    a[-f:] *= np.linspace(1, 0, f)[:, None]
        start = int(round((t * 1000 + shift) / 1000 * SAMPLE_RATE))
        if start < 0:
            a, start = a[-start:], 0
        if start >= n or not len(a):
            continue
        stop = min(n, start + len(a))
        out[start:stop] += a[:stop - start] * vol
        end = max(end, stop)
    return out[:max(int(dur * SAMPLE_RATE), end)]


def rec_music_from_file(meta, n):
    """Música montada do arquivo original (banda.ogg), nos trechos e na velocidade que tocaram."""
    out = np.zeros((n, 2), np.float32)
    got = False
    for seg in meta.get("segs", []):
        base = CATALOG_DIR if seg.get("base") == "catalogo" else SUAS_DIR
        src = base / Path(str(seg.get("id", ""))).name / "banda.ogg"
        if not src.exists():
            continue
        got = True
        frm, to, rate = float(seg["from"]), float(seg["to"]), float(seg.get("rate", 1) or 1)
        if to - frm < 0.05:
            continue
        cmd = ["ffmpeg", "-loglevel", "error", "-ss", f"{max(0.0, frm):.3f}", "-t", f"{to - max(0.0, frm):.3f}", "-i", str(src)]
        if abs(rate - 1) > 0.001:
            cmd += ["-af", f"atempo={min(2.0, max(0.5, rate)):.4f}"]
        cmd += ["-ar", str(SAMPLE_RATE), "-ac", "2", "-f", "s16le", "-"]
        raw = subprocess.run(cmd, capture_output=True, timeout=120).stdout
        x = np.frombuffer(raw, np.int16).astype(np.float32).reshape(-1, 2) / 32768.0
        at = int(round(float(seg["at"]) * SAMPLE_RATE)) + (int(round(-frm / rate * SAMPLE_RATE)) if frm < 0 else 0)
        if at < 0:
            x, at = x[-at:], 0
        stop = min(n, at + len(x))
        if stop > at:
            out[at:stop] += x[:stop - at]
    return out * float(meta.get("vol", 1)) if got else None


def write_wav(path, x):
    import wave
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def read_wav(path):
    import wave
    with wave.open(str(path), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
        return x.reshape(-1, w.getnchannels())


def soft_limit(x):
    """Segura os picos sem distorcer o resto (abaixo de 0,8 passa igual; acima, curva suave até 1)."""
    y = x.copy()
    big = np.abs(y) > 0.8
    y[big] = np.sign(y[big]) * (0.8 + 0.2 * np.tanh((np.abs(y[big]) - 0.8) / 0.2))
    return y


def rec_finish(music_webm, meta):
    """Para a gravação e salva bateria.wav e (se tinha música) musica_e_bateria.wav."""
    REC["on"] = False
    hits = len(REC["ev"])
    dur = float(meta.get("dur") or (time.time() - REC["t0"]))
    folder = REC_DIR / time.strftime("%Y-%m-%d_%H-%M-%S")
    folder.mkdir(parents=True, exist_ok=True)
    drums = rec_drums(dur, float(meta.get("shift", -REC["t0"] * 1000)))
    peak = float(np.max(np.abs(drums))) if len(drums) else 0
    if peak > 0.98:   # muitas batidas juntas: abaixa tudo por igual (nada estoura)
        drums *= 0.98 / peak
    write_wav(folder / "bateria.wav", drums)
    files = ["bateria.wav"]
    music = None
    try:
        if meta.get("segs"):
            music = rec_music_from_file(meta, len(drums))
        elif music_webm:   # banda tocada pelo painel (grooves): vem gravada do navegador
            tmp = folder / "musica.webm"
            tmp.write_bytes(music_webm)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(tmp), "-ar", str(SAMPLE_RATE), "-ac", "2",
                            str(folder / "musica_tmp.wav")], check=True, timeout=120)
            m = read_wav(folder / "musica_tmp.wav")
            (folder / "musica_tmp.wav").unlink()
            tmp.unlink()
            pad = int(round(float(meta.get("blobAt", 0)) * SAMPLE_RATE))
            m = np.concatenate([np.zeros((pad, 2), np.float32), m]) if pad > 0 else m[-pad:]
            music = np.pad(m, ((0, max(0, len(drums) - len(m))), (0, 0)))[:len(drums)]
    except Exception as e:   # noqa: BLE001 — sem a música, fica pelo menos a bateria
        print("gravacao: musica", e)
    if music is not None and np.max(np.abs(music)) > 0.001:
        write_wav(folder / "musica_e_bateria.wav", soft_limit(music[:len(drums)] + drums[:len(music)]))
        files.append("musica_e_bateria.wav")
    REC["ev"] = []
    return {"ok": True, "dir": folder.name, "files": files, "dur": round(dur, 1), "hits": hits}


def bot_take(song_id, version="Mid", human=True):
    """O "robô" toca uma das Suas músicas: as notas da bateria original (versão completa), com os sons do painel
    (kit atual, estúdio, graves/agudos, volume de cada peça e a variação de força), batidas no tempo exato.
    Salva gravacoes/robo/<música>/: bateria.wav, musica_e_bateria.wav e musica_sem_bateria.wav."""
    import random
    songs = json.loads((SUAS_DIR / "suas.json").read_text(encoding="utf-8"))
    song = next((x for x in songs if x["id"] == song_id), None)
    if not song:
        return {"error": "música não encontrada"}
    rng = random.Random(7)
    beats = np.array(song.get("beats") or [])
    # jeito de gente: cada batida sai um pouco antes ou depois (uns 12 ms), com uma "onda" lenta de correr e
    # segurar o tempo; peças batidas juntas (bumbo + chimbal) saem quase juntas, mas não idênticas
    drift_t = np.arange(0, float(song.get("dur", 600)) + 5, 2.0)
    drift = np.convolve(np.array([rng.gauss(0, 9) for _ in drift_t]), np.ones(4) / 4, mode="same")
    last_t, last_off = None, 0.0
    curve = cfg["gamma"]
    events = []
    with studio_lock:
        for note in song.get("times" + version) or song.get("timesFull") or []:
            t, lab = float(note[0]), str(note[1])
            if human:
                if last_t is not None and abs(t - last_t) < 0.005:
                    off = last_off + rng.gauss(0, 3)   # mesma batida com as duas mãos/pé
                else:
                    off = float(np.interp(t, drift_t, drift)) + max(-30.0, min(30.0, rng.gauss(-4, 11)))
                last_t, last_off = t, off
                t += off / 1000
            is_open = len(note) > 2 and note[2]
            pad = KICK_PAD if lab == "k" else int(lab)
            name = "hh_open" if (pad == HIHAT_PAD and is_open) else pad
            versions = sounds.get(name)
            if versions is None:
                continue
            on_beat = len(beats) and np.min(np.abs(beats - t)) < 0.03
            vel = {KICK_PAD: 112, 0: 112, 5: 120, 6: 92}.get(pad, 106)
            if pad == HIHAT_PAD:
                vel = 100 if is_open else (96 if on_beat else 76)
            vel = int(max(30, min(127, vel + (rng.randint(-13, 10) if human else rng.randint(-7, 7)))))
            snd = versions[humanize.layer_of(vel)][picker.pick(name)] if cfg.get("vary", 1) else versions[2][0]
            pc = cfg["pads"][pad]
            vol = min(1.0, (vel / 127) ** (curve * pc.get("con", 100) / 100) * pc.get("vol", 100) / 100 * min(1.0, cfg["master"]))
            events.append((t, snd, vol, "hh" if pad == HIHAT_PAD else pad))
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(SUAS_DIR / song_id / "banda.ogg"), "-ar", str(SAMPLE_RATE), "-ac", "2",
                          "-f", "s16le", "-"], capture_output=True, timeout=180).stdout
    music = np.frombuffer(raw, np.int16).astype(np.float32).reshape(-1, 2) / 32768.0 * 0.9
    drums = rec_drums(len(music) / SAMPLE_RATE, 0.0, events)
    n = max(len(music), len(drums))
    music = np.pad(music, ((0, n - len(music)), (0, 0)))
    drums = np.pad(drums, ((0, n - len(drums)), (0, 0)))
    mix = music + drums
    peak = float(np.max(np.abs(mix)))
    k = min(1.0, 0.95 / peak) if peak else 1.0   # mesma redução nas três faixas: os volumes continuam iguais entre elas
    safe = "".join(c for c in song["title"] if c not in '\\/:*?"<>|').strip()
    nome = {"Mid": "média", "Full": "completa", "Easy": "básica"}.get(version, version)
    folder = REC_DIR / "robo" / f"{safe} - {song.get('artist', '')} ({nome})".strip(" -")
    folder.mkdir(parents=True, exist_ok=True)
    write_wav(folder / "bateria.wav", drums * k)
    write_wav(folder / "musica_e_bateria.wav", mix * k)
    write_wav(folder / "musica_sem_bateria.wav", music * k)
    return {"ok": True, "dir": str(folder), "notes": len(events), "dur": round(n / SAMPLE_RATE, 1), "kit": cfg.get("kit")}


def find_port():
    for p in list_ports.comports():
        if p.vid == ARDUINO_VID:
            return p.device
    return None


def handle_line(line):
    if line.startswith("PAD:"):
        if not power["on"]:
            return
        parts = line.split(":")
        pad, vel = int(parts[1]), int(parts[2])
        diary.hit(pad, vel, int(parts[3]) if len(parts) > 3 else 0)
        play(pad, vel)
        broadcast({"type": "hit", "pad": pad, "vel": vel,
                   "peak": int(parts[3]) if len(parts) > 3 else 0, "t": time.time()})
    elif line.startswith("XL:"):
        _, pad, amps = line.split(":")
        broadcast({"type": "xl", "pad": int(pad), "amps": [int(a) for a in amps.split(",")]})
    elif line.startswith("PAIRS:"):
        # varredura dos pinos digitais: pares ligados agora (pedal pisado ou de contato fechado em repouso)
        pairs = [[int(a), int(b)] for a, b in (x.split("-") for x in line[6:].split())]
        broadcast({"type": "pairs", "pairs": pairs})
    elif line.startswith("SCAN:"):
        broadcast({"type": "scan", "us": int(line[5:])})
    elif line.startswith("XT:"):
        _, pad, ds = line.split(":")
        broadcast({"type": "xt", "pad": int(pad), "d": [None if d == "x" else int(d) for d in ds.split(",")]})
    elif line.startswith("XK:"):
        broadcast({"type": "xk", "amps": [int(a) for a in line[3:].split(",")]})
    elif line.startswith("XDROP:"):
        _, pad, amp, other = line.split(":")
        diary.drop(int(pad), int(amp), int(other))
        broadcast({"type": "xdrop", "pad": int(pad), "amp": int(amp), "other": int(other)})
    elif line.startswith("HH:"):
        hihat_update(line[3:].strip() == "1")
    elif line.startswith("PED:"):
        broadcast({"type": "ped", "raw": int(line[4:])})
    elif line.startswith("N:"):
        _, pad, value = line.split(":")
        broadcast({"type": "noise", "pad": int(pad), "v": int(value)})
    elif line.startswith("TL:"):
        _, pad, amp, bins = line.split(":")
        broadcast({"type": "tail", "pad": int(pad), "amp": int(amp), "bins": [int(b) for b in bins.split(",")]})
    elif line.startswith("L:"):
        _, pad, value = line.split(":")
        diary.level(int(pad), int(value))
        broadcast({"type": "lvl", "pad": int(pad), "v": int(value)})
    elif line.startswith("CFG "):
        pad, *pairs = line[4:].split()
        fw = {k: int(v) for k, v in (pair.split("=") for pair in pairs)}
        broadcast({"type": "fw", "pad": int(pad), "cfg": fw})


rx = {"last": 0.0, "scan": False}   # hora da última linha do Arduino; varredura de pedais fica muda de propósito


def serial_watchdog():
    """Se o Arduino ficar mudo por 3 s (ele manda o nível a cada 25 ms), anota onde a leitura parou e reabre a porta."""
    import sys, traceback
    while True:
        time.sleep(1)
        s = ser
        if s is None or rx["scan"] or time.time() - rx["last"] < 3:
            continue
        print(f"{time.strftime('%H:%M:%S')} Arduino mudo há {time.time() - rx['last']:.0f} s: reabrindo a porta", flush=True)
        reader = serial_thread.get("t")
        if reader is not None:
            frame = sys._current_frames().get(reader.ident)
            if frame is not None:
                print("  leitura parada em: " + " <- ".join(f"{f.name}:{f.lineno}" for f in reversed(traceback.extract_stack(frame)[-6:])), flush=True)
        rx["last"] = time.time()
        try:
            s.close()
        except Exception:
            pass


serial_thread = {}


def serial_loop():
    global ser
    serial_thread["t"] = threading.current_thread()
    while True:
        port = find_port()
        if port is None:
            time.sleep(1)
            continue
        try:
            s = serial.Serial(port, BAUD, timeout=0.2)
        except serial.SerialException:
            time.sleep(1)
            continue
        with lock:
            ser = s
        rx["last"] = time.time()
        status.update(connected=True, port=port)
        broadcast({"type": "status", **status})
        print(f"Conectado em {port}", flush=True)
        time.sleep(1.5)
        threading.Thread(target=push_config, daemon=True).start()
        try:
            while True:
                line = s.readline().decode(errors="ignore").strip()
                if line:
                    rx["last"] = time.time()
                    try:
                        handle_line(line)
                    except (ValueError, IndexError):
                        pass
        except (serial.SerialException, OSError) as err:
            now = time.time()
            names = ["Caixa", "Tom 1", "Tom 2", "Surdo", "Chimbal", "Crash", "Ride", "Bumbo"]
            before = [f"{names[h['pad']]} {h['vel']} ({now - h['t']:.1f}s antes)" for h in list(PLAYLOG) if now - h["t"] < 3]
            print(f"{time.strftime('%H:%M:%S')} queda da serial: {type(err).__name__}: {err}", flush=True)
            print(f"  batidas nos 3 s antes: {', '.join(before) or 'nenhuma'}", flush=True)
        finally:
            with lock:
                ser = None
            s.close()
            status.update(connected=False, port=None)
            broadcast({"type": "status", **status})
            print("Desconectado. Reconectando...", flush=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, body, content_type, code=200):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, rel, base=None):
        """Áudio (com Range: o navegador precisa para pular para um trecho) e foto/capa de uma música."""
        parts = Path(rel).parts
        kinds = {"banda.ogg": "audio/ogg", "bateria.ogg": "audio/ogg", "artista.jpg": "image/jpeg", "capa.jpg": "image/jpeg"}
        if len(parts) != 2 or parts[1] not in kinds or parts[0].startswith("."):
            self._send(b"nao encontrado", "text/plain", 404)
            return
        f = (base or CATALOG_DIR) / parts[0] / parts[1]
        if not f.exists():
            self._send(b"nao encontrado", "text/plain", 404)
            return
        size = f.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = int(b) if a and b else size - 1
        with open(f, "rb") as fh:
            fh.seek(start)
            data = fh.read(end - start + 1)
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", kinds[parts[1]])
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(data)))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "max-age=3600")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (ConnectionError, OSError):
            pass

    def _json(self, obj, code=200):
        self._send(json.dumps(obj).encode(), "application/json", code)

    def do_GET(self):
        if self.path in ("/monitor", "/monitor.html") or (self.path == "/" and self.server.server_address[1] == MONITOR_PORT):
            self._send((ROOT / "monitor.html").read_bytes(), "text/html; charset=utf-8")
            return
        if self.path in ("/", "/index.html"):
            html = (ROOT / "index.html").read_text(encoding="utf-8")
            cat = CATALOG_DIR / "catalogo.json"
            if cat.exists():
                html = html.replace("/*CATALOG*/[]", cat.read_text(encoding="utf-8"), 1)
            suas = SUAS_DIR / "suas.json"
            if suas.exists():
                html = html.replace("/*SUAS*/[]", suas.read_text(encoding="utf-8"), 1)
            self._send(html.encode("utf-8"), "text/html; charset=utf-8")
        elif self.path.startswith("/tex/"):
            parts = Path(self.path[len("/tex/"):]).parts
            f = ROOT / "sounds" / "tex" / parts[0] / parts[-1] if len(parts) == 2 else None
            if f and f.suffix == ".jpg" and f.exists():
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.send_header("Cache-Control", "max-age=86400")
                self.end_headers()
                self.wfile.write(f.read_bytes())
            else:
                self._send(b"nao encontrado", "text/plain", 404)
        elif self.path.startswith("/gravacoes/"):
            parts = self.path.split("?")[0].split("/")
            f = REC_DIR / Path(urllib.parse.unquote(parts[2] if len(parts) > 2 else "")).name / Path(parts[-1]).name
            if f.suffix == ".wav" and f.exists():
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(f.stat().st_size))
                if "download" in self.path:
                    self.send_header("Content-Disposition", f'attachment; filename="{parts[2]}_{f.name}"')
                self.end_headers()
                self.wfile.write(f.read_bytes())
            else:
                self._send(b"nao encontrado", "text/plain", 404)
        elif self.path.startswith("/logo/"):
            f = ROOT / "logo" / Path(self.path[len("/logo/"):]).name
            if f.suffix == ".png" and f.exists():
                self._send(f.read_bytes(), "image/png")
            else:
                self._send(b"nao encontrado", "text/plain", 404)
        elif self.path.startswith("/hdri/"):
            f = ROOT / "sounds" / "hdri" / Path(self.path[len("/hdri/"):]).name
            if f.suffix in (".hdr", ".jpg") and f.exists():   # foto 360° e a miniatura do menu
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg" if f.suffix == ".jpg" else "application/octet-stream")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.send_header("Cache-Control", "max-age=86400")
                self.end_headers()
                self.wfile.write(f.read_bytes())
            else:
                self._send(b"nao encontrado", "text/plain", 404)
        elif self.path.startswith("/catalogo/"):
            self._send_file(self.path[len("/catalogo/"):])
        elif self.path.startswith("/suas/"):
            self._send_file(urllib.parse.unquote(self.path[len("/suas/"):]), SUAS_DIR)
        elif self.path in ("/kit3d.js", "/ambiente.js"):
            self._send((ROOT / self.path[1:]).read_bytes(), "text/javascript; charset=utf-8")
        elif self.path == "/api/state":
            self._json({"cfg": cfg, "status": status, "on": power["on"], "image": bool(list(UPLOADS.glob("kit.*"))),
                        "hh": {"closed": hihat["closed"], "raw": hihat["raw"]},
                        "kits": [{"id": k, "name": n, "desc": d} for k, (n, d) in kits.KITS.items()]})
        elif self.path == "/api/playlog":
            grid = {str(k): [[snd_stats(x) for x in row] for row in v] for k, v in sounds.items()}
            self._json({"log": list(PLAYLOG), "sounds": grid, "num": pygame.mixer.get_num_channels(), "master": cfg["master"]})
        elif self.path.startswith("/api/levels"):
            # resumo do sinal de cada entrada nos últimos N segundos (repouso, picos), inclusive pads desligados
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            secs = max(5.0, min(600.0, float(q.get("sec", ["60"])[0])))
            _, _, lvl, _ = diary.snapshot(secs / 60)
            out = {}
            for pad in range(7):
                v = sorted(x[2] for x in lvl if x[1] == pad)
                if v:
                    at = lambda f: v[min(len(v) - 1, int(f * len(v)))]
                    out[pad] = {"n": len(v), "p10": at(0.1), "p50": at(0.5), "p90": at(0.9), "p98": at(0.98), "max": v[-1], "input": cfg["pins"][pad]}
            self._json(out)
        elif self.path.startswith("/api/diag"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            minutes = max(0.5, min(10.0, float(q.get("min", ["5"])[0])))
            self._json(diag.analyze(diary, cfg, lambda i: fw_value(i, "thr"), minutes))
        elif self.path == "/api/presets":
            self._json({"presets": [{"name": n, "saved": p.get("saved", "")} for n, p in load_presets().items()]})
        elif self.path == "/api/progress":
            self._json(json.loads(PROGRESS_PATH.read_text(encoding="utf-8")) if PROGRESS_PATH.exists() else {})
        elif self.path.startswith("/sounds/"):
            # samples da banda (baixados por tools/baixar_sons.py)
            f = ROOT / "sounds" / Path(self.path[len("/sounds/"):]).name
            if f.suffix == ".json" and f.exists():
                self._send(f.read_bytes(), "application/json")
            else:
                self._send(b"sem som", "text/plain", 404)
        elif self.path.startswith("/kit-image"):
            files = list(UPLOADS.glob("kit.*"))
            if files:
                self.send_response(200)
                self.send_header("Content-Type", IMAGE_TYPES.get(files[0].suffix.lower(), "application/octet-stream"))
                data = files[0].read_bytes()
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                self.wfile.write(data)
            else:
                self._send(b"sem imagem", "text/plain", 404)
        elif self.path == "/events":
            self._events()
        else:
            self._send(b"nao encontrado", "text/plain", 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        limit = MAX_AUDIO if self.path in ("/api/suas", "/api/rec/stop") else MAX_IMAGE
        raw = self.rfile.read(length) if length <= limit else b""
        if self.path == "/api/suas":
            name = Path(urllib.parse.unquote(self.headers.get("X-Filename", "musica.mp3"))).name
            if Path(name).suffix.lower() not in AUDIO_TYPES or not raw:
                self._json({"error": "use MP3, WAV, FLAC, OGG ou M4A de até 80 MB"}, 400)
                return
            (SUAS_DIR / "upload").mkdir(parents=True, exist_ok=True)
            dest = SUAS_DIR / "upload" / name
            dest.write_bytes(raw)
            threading.Thread(target=process_sua, args=(dest,), daemon=True).start()
            self._json({"ok": True})
            return
        if self.path == "/api/restart":
            self._json({"ok": True})
            threading.Thread(target=restart_self, daemon=True).start()
            return
        if self.path == "/api/rec":
            body = json.loads(raw or b"{}")
            if body.get("on"):
                REC.update(on=True, t0=time.time(), ev=[])
                self._json({"ok": True, "t0": REC["t0"]})
            elif body.get("open"):
                folder = REC_DIR / Path(str(body.get("dir", ""))).name
                if folder.is_dir() and hasattr(os, "startfile"):
                    os.startfile(folder)   # noqa: S606 — abre a pasta no Explorer
                self._json({"ok": True})
            else:
                REC["on"] = False
                self._json({"ok": True})
            return
        if self.path == "/api/rec/bot":
            body = json.loads(raw or b"{}")
            self._json(bot_take(str(body.get("id", "")), str(body.get("version", "Mid")), bool(body.get("human", True))))
            return
        if self.path == "/api/rec/stop":   # corpo: a música gravada pelo navegador (webm), pode vir vazio
            if not REC["on"] and not REC["ev"]:
                self._json({"error": "não estava gravando"}, 400)
                return
            try:
                meta = json.loads(urllib.parse.unquote(self.headers.get("X-Meta", "") or "{}"))
            except ValueError:
                meta = {}
            self._json(rec_finish(raw, meta))
            return
        if self.path == "/api/kit-image":
            ext = Path(self.headers.get("X-Filename", "kit.png")).suffix.lower()
            if ext not in IMAGE_TYPES or not raw:
                self._json({"error": "imagem inválida (use png, jpg ou webp, até 15 MB)"}, 400)
                return
            UPLOADS.mkdir(exist_ok=True)
            for old in UPLOADS.glob("kit.*"):
                old.unlink()
            (UPLOADS / f"kit{ext}").write_bytes(raw)
            self._json({"ok": True})
            return
        body = json.loads(raw or b"{}")
        if self.path == "/api/suas-rename":
            title = str(body.get("title", "")).strip()[:120]
            artist = str(body.get("artist", "")).strip()[:120]
            if not title:
                self._json({"error": "o nome da música não pode ficar vazio"}, 400)
                return
            item = rename_sua(str(body.get("id", "")), title, artist, bool(body.get("photos")))
            if item is None:
                self._json({"error": "música não encontrada"}, 404)
                return
            self._json({"ok": True, "item": {k: item.get(k) for k in ("id", "title", "artist", "album", "year", "focus", "photos")}})
            return
        if self.path == "/api/suas-link":
            url = str(body.get("url", "")).strip()
            if not url.startswith(("http://", "https://")):
                self._json({"error": "cole um link começando com https://"}, 400)
                return
            threading.Thread(target=process_link, args=(url,), daemon=True).start()
            self._json({"ok": True})
            return
        if self.path == "/api/kitmap":
            clean = {}
            for key, spot in body.get("map", {}).items():
                if str(key).isdigit() and 0 <= int(key) < NUM_PADS:
                    clean[str(key)] = {k: float(spot[k]) for k in ("x", "y", "d")}
            cfg["kitmap"] = clean
            save_config()
            self._json({"kitmap": clean})
        elif self.path == "/api/config":
            pad = body.get("pad")
            for key, value in body.items():
                if key in ("kickpins", "hhpins") and valid_pair(value):
                    cfg[key] = [int(n) for n in value]
                    send_cmd(f"SET {'pedalpins' if key == 'kickpins' else 'hhpins'} {cfg[key][0]} {cfg[key][1]}")
                elif key == "pedalscan":
                    rx["scan"] = bool(value)
                    rx["last"] = time.time()
                    send_cmd(f"SET scan {1 if value else 0}")
                elif key == "swap":
                    i, j = (int(n) for n in value)
                    if 0 <= i < 7 and 0 <= j < 7 and i != j:
                        swap_parts(i, j)
                        threading.Thread(target=push_config, daemon=True).start()
                        broadcast({"type": "cfg", "cfg": cfg})
                elif key == "pins" and valid_pins(value):
                    for i, n in enumerate(int(v) for v in value):
                        if cfg["pins"][i] != n:
                            cfg["pins"][i] = n
                            send_cmd(f"SET {i} pin {n}")
                elif key == "kit" and str(value) in kits.KITS:
                    if cfg.get("kit") != str(value):
                        cfg["kit"] = str(value)
                        threading.Thread(target=switch_kit, args=(cfg["kit"],), daemon=True).start()
                elif key == "ambient" and str(value) in AMBIENTS:
                    cfg["ambient"] = str(value)
                    apply_studio("ambient")
                elif key in GLOBAL_DEFAULTS:
                    old = float(cfg.get(key) or 0)
                    cfg[key] = float(value)
                    if key == "gain" and bool(old) != bool(cfg[key]):
                        rescale_for_gain(2 if cfg[key] else 0.5)
                    if key == "master" and max(old, cfg[key]) > 1:
                        threading.Thread(target=render_sounds, daemon=True).start()
                    if key in FIRMWARE_GLOBALS:
                        send_cmd(f"SET {key} {fw_global(key)}")
                    if key in STUDIO_KEYS:
                        apply_studio(key)
                    if key == "sens":
                        push_thresholds()
                    if key == "hhinv" and hihat["raw"] is not None:
                        hihat_update(hihat["raw"])
                elif key in PAD_KEYS and pad is not None and 0 <= int(pad) < NUM_PADS:
                    cfg["pads"][int(pad)][key] = int(value)
                    if key not in SOUND_KEYS:
                        send_cmd(f"SET {int(pad)} {key} {fw_value(int(pad), key)}")
                    if key == "thr" and int(pad) != KICK_PAD:
                        send_cmd(f"SET {int(pad)} max {fw_value(int(pad), 'max')}")
            save_config()
            self._json({"cfg": cfg})
        elif self.path == "/api/diag":
            if body.get("clear"):
                diary.clear()
            self._json({"ok": True})
        elif self.path == "/api/progress":
            PROGRESS_PATH.write_text(json.dumps(body, indent=1, ensure_ascii=False), encoding="utf-8")
            self._json({"ok": True})
        elif self.path == "/api/xm":
            if "learn" in body:
                send_cmd(f"SET learn {int(bool(body['learn']))}")
            if "tail" in body:
                send_cmd(f"SET tail {int(bool(body['tail']))}")
            if body.get("clear"):
                cfg["xm"] = {}
                cfg["xk"] = {}
                send_cmd("SET xm clear")
                send_cmd("SET kick clear")
            for pad, amp in body.get("kick", {}).items():
                if 0 <= int(pad) < 7:
                    cfg["xk"][str(int(pad))] = max(1, min(1023, int(amp)))
                    send_cmd(f"SET kick {int(pad)} {cfg['xk'][str(int(pad))]}")
                    time.sleep(0.03)
            for pair, pct in body.get("set", {}).items():
                src, dst = (int(n) for n in pair.split(":"))
                if 0 <= src < 7 and 0 <= dst < 7 and src != dst:
                    pct = max(1, min(250, int(pct)))
                    cfg["xm"][f"{src}:{dst}"] = pct
                    send_cmd(f"SET xm {src} {dst} {pct}")
                    time.sleep(0.03)
            save_config()
            broadcast({"type": "cfg", "cfg": cfg})
            self._json({"xm": cfg["xm"]})
        elif self.path == "/api/presets":
            action = body.get("action")
            name = str(body.get("name", "")).strip()[:40]
            presets = load_presets()
            if action == "save" and name:
                presets[name] = snapshot()
                save_presets(presets)
            elif action == "load" and name in presets:
                apply_snapshot(presets[name])
            elif action == "delete" and name in presets:
                del presets[name]
                save_presets(presets)
            elif action not in ("save", "load", "delete") or (action == "save" and not name):
                self._json({"error": "pedido inválido"}, 400)
                return
            self._json({"presets": [{"name": n, "saved": p.get("saved", "")} for n, p in presets.items()]})
        elif self.path == "/api/hhauto":
            was = hihat["auto"]
            hihat["auto"] = bool(body.get("open"))
            hihat["shut"] = bool(body.get("shut")) and not hihat["auto"]
            # fechou: abafa o chimbal aberto que ainda está soando (como pisar no pedal)
            if was and not hihat["auto"]:
                hh_choke(130)   # o prato de cima encosta e o som morre rápido, mas não seco
            self._json({"open": hihat["auto"]})
        elif self.path == "/api/power":
            power["on"] = bool(body.get("on", True))
            broadcast({"type": "power", "on": power["on"]})
            self._json({"on": power["on"]})
        elif self.path == "/api/test":
            play(int(body.get("pad", 0)), int(body.get("vel", 100)))
            self._json({"ok": True})
        else:
            self._send(b"nao encontrado", "text/plain", 404)

    def _events(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        q = queue.Queue()
        clients.append(q)
        try:
            q.put({"type": "status", **status})
            if hihat["used"]:
                q.put({"type": "hh", "closed": hihat["closed"], "used": True})
            while True:
                try:
                    msg = q.get(timeout=15)
                    self.wfile.write(f"data: {json.dumps(msg)}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            clients.remove(q)


def restart_self():
    """Reinicia o servidor: solta a serial, abre um processo novo (que espera a porta ficar livre) e sai.
    A página não recarrega: só reconecta em /events e continua na mesma tela."""
    time.sleep(0.3)   # deixa a resposta do pedido chegar no navegador
    print(f"{time.strftime('%H:%M:%S')} reiniciando o servidor...", flush=True)
    with lock:
        try:
            if ser is not None:
                ser.close()
        except Exception:   # noqa: BLE001
            pass
    log = open(ROOT / "server.log", "ab")
    # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP: console escondido. (DETACHED_PROCESS não serve: o python do .venv
    # abre o python de verdade por baixo, e esse ganhava uma janela de cmd nova; fechar a janela matava o servidor)
    flags = 0x08000000 | 0x00000200 if os.name == "nt" else 0
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], cwd=os.getcwd(),
                     stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags, close_fds=True)
    os._exit(0)


def bind_retry(port, tries=40):
    """Abre a porta; se o servidor anterior ainda está saindo (reinício), tenta de novo por alguns segundos."""
    for i in range(tries):
        try:
            return ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(0.25)


def main():
    pygame.mixer.pre_init(SAMPLE_RATE, -16, 2, 256)
    pygame.mixer.init()
    pygame.mixer.set_num_channels(64)
    pygame.mixer.set_reserved(1)  # canal 0 fica para o som de fundo do modo estúdio
    load_config()
    load_kit(cfg["kit"])
    render_sounds()
    update_ambient()
    threading.Thread(target=serial_loop, daemon=True).start()
    threading.Thread(target=serial_watchdog, daemon=True).start()
    server = bind_retry(HTTP_PORT)
    try:   # segunda porta: o monitor serial abre direto em http://localhost:8766
        mon = bind_retry(MONITOR_PORT, 12)
        threading.Thread(target=mon.serve_forever, daemon=True).start()
        print(f"Monitor serial em http://127.0.0.1:{MONITOR_PORT}", flush=True)
    except OSError:
        pass
    print(f"Painel em http://127.0.0.1:{HTTP_PORT}  (Ctrl+C para sair)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
