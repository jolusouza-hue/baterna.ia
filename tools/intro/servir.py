"""Gera a intro do baterna.ia (vídeo) a partir do intro.html.

    .venv\\Scripts\\python tools\\intro\\servir.py      -> abra http://127.0.0.1:8792 e clique em "Exportar tudo"

A página desenha cada quadro e manda para cá. Aqui o ffmpeg monta os vídeos (com o som das baquetas,
usando as amostras do kit Rock) na pasta intro/ do projeto:
  fundo branco/laranja  -> .mp4 (H.264)
  fundo transparente    -> .mov (ProRes 4444, para Premiere/DaVinci/Final Cut/CapCut) e .webm (VP9, para web)
"""
import json
import shutil
import subprocess
import sys
import wave
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
KIT = ROOT / "painel" / "sounds" / "kits" / "rock"
OUT = ROOT / "intro"
TMP = OUT / "_quadros"
SR = 48000
NAMES = {
    "branco": "baterna.ia_intro_fundo-branco",
    "laranja": "baterna.ia_intro_fundo-laranja",
    "escuro": "baterna.ia_intro_transparente_texto-escuro",
    "claro": "baterna.ia_intro_transparente_texto-claro",
}


def load(name):
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(KIT / f"{name}.wav"), "-ar", str(SR), "-ac", "2",
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def mix(sounds, dur):
    out = np.zeros((int(dur * SR), 2), np.float32)
    for s in sounds:
        x = load(s["pad"]) * float(s["g"])
        a = int(round(float(s["t"]) * SR))
        b = min(len(out), a + len(x))
        out[a:b] += x[:b - a]
    peak = float(np.max(np.abs(out))) or 1
    out *= 0.89 / peak   # cerca de -1 dB
    fade = int(0.25 * SR)   # o fim do prato some suave no último quarto de segundo
    out[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return out


def write_wav(path, x):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def build(meta):
    v, fps = meta["v"], int(meta["fps"])
    frames = TMP / v
    OUT.mkdir(exist_ok=True)
    som = OUT / "baterna.ia_intro_som.wav"
    write_wav(som, mix(meta["sounds"], float(meta["dur"])))
    src = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(frames / "%04d.png"), "-i", str(som)]
    name = NAMES[v]
    files = []
    if meta.get("alpha"):
        subprocess.run(src + ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0",
                              "-c:a", "pcm_s16le", str(OUT / f"{name}.mov")], check=True)
        subprocess.run(src + ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "18", "-row-mt", "1",
                              "-c:a", "libopus", "-b:a", "160k", str(OUT / f"{name}.webm")], check=True)
        files += [f"{name}.mov", f"{name}.webm"]
    else:
        subprocess.run(src + ["-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p",
                              "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", str(OUT / f"{name}.mp4")], check=True)
        files.append(f"{name}.mp4")
    # último quadro em PNG (serve de capa/miniatura)
    last = sorted(frames.glob("*.png"))[-1]
    shutil.copy(last, OUT / f"{name}_final.png")
    shutil.rmtree(frames)
    if TMP.exists() and not any(TMP.iterdir()):
        TMP.rmdir()
    return {"ok": True, "files": files + [f"{name}_final.png", som.name]}


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(HERE), **k)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self.path = "/intro.html"
        if self.path.startswith("/som/"):
            f = KIT / Path(self.path[5:]).name
            if f.suffix == ".wav" and f.exists():
                data = f.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self.send_error(404)
            return
        super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if u.path == "/quadro":
            q = parse_qs(u.query)
            v = q["v"][0]
            if v not in NAMES:
                self.send_error(400)
                return
            d = TMP / v
            d.mkdir(parents=True, exist_ok=True)
            (d / f"{int(q['i'][0]):04d}.png").write_bytes(body)
            res = {"ok": True}
        elif u.path == "/montar":
            meta = json.loads(body)
            if meta.get("v") not in NAMES:
                self.send_error(400)
                return
            res = build(meta)
        else:
            self.send_error(404)
            return
        data = json.dumps(res).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8792
    print(f"intro: http://127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
