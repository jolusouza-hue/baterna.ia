"""Baixa os cenários 360° (fotos HDR) e as texturas do palco 3D, todos do Poly Haven (licença CC0, domínio público).

Grava painel/sounds/hdri/<id>.hdr (2K) e painel/sounds/tex/<id>/{diff,nor,rough}.jpg (2K) e depois gera as
miniaturas do menu com tools/miniaturas.py. Já baixados são pulados. São uns 200 MB.
Uso: .venv\\Scripts\\python.exe tools\\baixar_cenarios.py
"""
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

try:   # certificados do Windows (em algumas máquinas o Python sozinho não confia na cadeia HTTPS)
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

ROOT = Path(__file__).resolve().parent.parent
SOUNDS = ROOT / "painel" / "sounds"
API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "baterna-setup"}

HDRIS = [
    "basement_boxing_ring", "billiard_hall", "cobblestone_street_night", "colorful_studio", "dancing_hall",
    "empty_warehouse_01", "garage", "industrial_wooden_attic", "kart_club", "lilienstein", "misty_pines",
    "moonless_golf", "music_hall_01", "neon_photostudio", "photo_studio_loft_hall", "rooftop_night", "school_hall",
    "shanghai_bund", "snowy_park_01", "theater_01", "tv_studio", "umhlanga_sunrise", "warm_bar",
    "warm_restaurant_night", "wooden_studio_09", "wooden_studio_14",
]
TEXTURES = ["beige_wall_001", "black_walnut_veneer_01", "fabric_leather_02", "herringbone_parquet", "painted_brick",
            "quatrefoil_jacquard_fabric"]
# mapa do Poly Haven -> nome do arquivo usado pelo palco 3D (normal no padrão OpenGL, o do three.js)
MAPS = {"Diffuse": "diff", "nor_gl": "nor", "Rough": "rough"}


def get_json(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def download(url, dest, size=None):
    if dest.exists() and (size is None or dest.stat().st_size == size):
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.replace(dest)
    return True


def main():
    fails = []
    for i, hid in enumerate(HDRIS, 1):
        try:
            f = get_json(API + hid)["hdri"]["2k"]["hdr"]
            new = download(f["url"], SOUNDS / "hdri" / f"{hid}.hdr", f.get("size"))
            print(f"cenário {i}/{len(HDRIS)} {hid}: {'baixado' if new else 'já tinha'}", flush=True)
        except Exception as e:   # sem internet, arquivo mudou de nome no site...
            fails.append(hid)
            print(f"cenário {hid}: ERRO {e}", flush=True)
    for tid in TEXTURES:
        try:
            files = get_json(API + tid)
            for key, name in MAPS.items():
                f = files[key]["2k"]["jpg"]
                download(f["url"], SOUNDS / "tex" / tid / f"{name}.jpg", f.get("size"))
            print(f"textura {tid}: ok", flush=True)
        except Exception as e:
            fails.append(tid)
            print(f"textura {tid}: ERRO {e}", flush=True)
    (SOUNDS / "hdri" / "CREDITOS.txt").write_text(
        "Cenários 360° e texturas: Poly Haven (polyhaven.com), licença CC0 (domínio público).\n", encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "tools" / "miniaturas.py")], check=False)
    if fails:
        sys.exit("não baixou: " + ", ".join(fails))


if __name__ == "__main__":
    main()
