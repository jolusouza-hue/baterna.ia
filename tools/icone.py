"""Ícone do baterna.ia (logo 5C: caixa vista de lado com duas baquetas, num quadrado laranja) em PNG.

    .venv\\Scripts\\python tools\\icone.py      -> painel/logo/icone-1024.png (e os tamanhos do iPhone/iPad)

O montar_app.py usa icone(tamanho) para trocar o ícone da casca do app.
"""
from pathlib import Path

from PIL import Image, ImageDraw

LARANJA = (255, 90, 31)
CORPO = (255, 181, 154)    # branco 55% sobre o laranja
TINTA = (17, 17, 17)


def icone(size, tile=True):
    """Desenha no grid de 72 (o mesmo do SVG do painel) em 4x e reduz, para as bordas ficarem lisas."""
    S = size * 4
    k = S / 72
    im = Image.new("RGBA", (S, S), LARANJA + (255,) if tile else (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    p = lambda x, y: (x * k, y * k)
    # corpo do tambor: retângulo + metade de baixo de uma elipse
    d.rectangle([*p(12, 48), *p(60, 56)], fill=CORPO)
    d.ellipse([*p(12, 47), *p(60, 65)], fill=CORPO)
    d.ellipse([*p(12, 39), *p(60, 57)], fill=(255, 255, 255))   # pele
    for (x0, y0), (x1, y1) in (((20, 10), (33, 45)), ((52, 10), (39, 45))):   # baquetas
        w = 4.5 * k
        d.line([*p(x0, y0), *p(x1, y1)], fill=TINTA, width=round(w))
        for x, y in ((x0, y0), (x1, y1)):
            cx, cy = p(x, y)
            d.ellipse([cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], fill=TINTA)
    return im.resize((size, size), Image.LANCZOS).convert("RGB" if tile else "RGBA")


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "painel" / "logo"
    out.mkdir(exist_ok=True)
    for n in (1024, 180, 152, 120):
        icone(n).save(out / f"icone-{n}.png")
    print("ok", out)
