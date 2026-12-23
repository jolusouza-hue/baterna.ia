"""Gera as miniaturas dos cenários 360° (painel/sounds/hdri/<nome>.jpg) a partir das fotos .hdr.

Pega a faixa do meio da foto (onde ficam as paredes e o horizonte), ajusta a exposição pelo brilho médio
e salva um JPG pequeno para o menu "Visual e cenário".

    .venv\\Scripts\\python tools\\miniaturas.py
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

HDRI = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "hdri"
W, H = 400, 160


def read_hdr(path):
    data = path.read_bytes()
    pos = 0
    while True:   # cabeçalho até a linha em branco
        end = data.index(b"\n", pos)
        line = data[pos:end]
        pos = end + 1
        if not line.strip():
            break
    end = data.index(b"\n", pos)
    dims = data[pos:end].split()
    pos = end + 1
    h, w = int(dims[1]), int(dims[3])
    img = np.zeros((h, w, 4), np.uint8)
    buf = memoryview(data)
    for y in range(h):
        if buf[pos] != 2 or buf[pos + 1] != 2:   # sem RLE: pixels crus
            img[y] = np.frombuffer(data, np.uint8, w * 4, pos).reshape(w, 4)
            pos += w * 4
            continue
        pos += 4
        for c in range(4):
            x = 0
            row = img[y, :, c]
            while x < w:
                n = buf[pos]
                pos += 1
                if n > 128:
                    n -= 128
                    row[x:x + n] = buf[pos]
                    pos += 1
                else:
                    row[x:x + n] = np.frombuffer(data, np.uint8, n, pos)
                    pos += n
                x += n
    e = img[..., 3].astype(np.int32)
    scale = np.where(e > 0, np.ldexp(1.0, e - 136), 0.0)
    return img[..., :3].astype(np.float64) * scale[..., None]


def thumb(src, dst):
    rgb = read_hdr(src)
    h = rgb.shape[0]
    band = rgb[int(h * 0.30):int(h * 0.66)]
    lum = 0.2126 * band[..., 0] + 0.7152 * band[..., 1] + 0.0722 * band[..., 2]
    expo = 0.22 / max(1e-4, float(np.exp(np.mean(np.log(lum + 1e-4)))))
    x = band * expo
    x = x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14)   # ACES (aproximação)
    x = np.clip(x, 0, 1) ** (1 / 2.2)
    im = Image.fromarray((x * 255).astype(np.uint8)).resize((W, H), Image.LANCZOS)
    im.save(dst, quality=82, optimize=True)


if __name__ == "__main__":
    files = sorted(HDRI.glob("*.hdr"))
    for f in files:
        out = f.with_suffix(".jpg")
        if out.exists() and out.stat().st_mtime > f.stat().st_mtime and "--todas" not in sys.argv:
            continue
        thumb(f, out)
        print("ok", out.name)
