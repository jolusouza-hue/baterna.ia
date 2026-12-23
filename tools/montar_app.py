"""Monta o app do iPhone: junta o painel, os kits, os cenários 3D e as músicas numa pasta (~/Badrums-app/www)
e, se receber a "casca" (o .ipa sem arquivos que o GitHub Actions monta), gera ~/Badrums-app/baterna.ia.ipa.

    .venv\\Scripts\\python tools\\montar_app.py                      só a pasta www (para testar no PC)
    .venv\\Scripts\\python tools\\montar_app.py --casca casca.ipa    pasta + baterna.ia.ipa (para o SideStore)
    --sem-musicas   deixa as músicas de fora (app bem menor)
    --ogg           não converte as músicas para .m4a (o iPhone pode não tocar .ogg)

Quais das "Suas músicas" vão no app: app_musicas.txt na raiz do projeto, um id por linha
(o nome da pasta em painel/sounds/suas; linhas com # são ignoradas). Sem esse arquivo vão todas.
As 14 do catálogo livre vão sempre (a Trilha usa).

Os ajustes do PC (config.json, presets.json, progress.json) vão junto como ponto de partida do app.
"""
import argparse
import json
import shutil
import subprocess
import sys
import io
import plistlib
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAINEL = ROOT / "painel"
SOUNDS = PAINEL / "sounds"
# fora do OneDrive: são ~1,5 GB que não precisam ser sincronizados
OUT = Path.home() / "Badrums-app"
APP_NAME = "baterna.ia"   # nome do app (tela do iPhone e arquivo .ipa)
WWW = OUT / "www"
CACHE = OUT / "cache"
sys.path.insert(0, str(PAINEL))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from icone import icone  # noqa: E402  (ícone do app, logo 5C)


def copy(src, dst):
    """Copia só se mudou (tamanho ou data), para montar de novo ser rápido."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() and dst.stat().st_size == src.stat().st_size and dst.stat().st_mtime >= src.stat().st_mtime:
        return
    shutil.copy2(src, dst)


def to_m4a(src, dst):
    """Converte .ogg para .m4a (AAC), guardando a conversão na pasta cache."""
    cached = CACHE / src.relative_to(SOUNDS).with_suffix(".m4a")
    if not cached.exists() or cached.stat().st_mtime < src.stat().st_mtime:
        cached.parent.mkdir(parents=True, exist_ok=True)
        print(f"  convertendo {src.relative_to(SOUNDS)}", flush=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:a", "aac", "-b:a", "160k", str(cached)], check=True)
    copy(cached, dst)


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def chosen_songs():
    """Ids escolhidos em app_musicas.txt (None = todas)."""
    path = ROOT / "app_musicas.txt"
    if not path.exists():
        return None
    ids = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if line:
            ids.add(line)
    return ids


def build(songs=True, m4a=True):
    WWW.mkdir(parents=True, exist_ok=True)
    pick = chosen_songs()
    allowed = lambda base, sid: base != "suas" or pick is None or sid in pick
    keep = set()

    def put(src, rel):
        dst = WWW / rel
        keep.add(dst)
        copy(src, dst)

    # painel: o index.html leva o catálogo e "suas músicas" embutidos (como o servidor faz) e carrega o app.js antes de tudo
    html = (PAINEL / "index.html").read_text(encoding="utf-8")
    for marker, path in (("/*CATALOG*/[]", SOUNDS / "catalogo" / "catalogo.json"), ("/*SUAS*/[]", SOUNDS / "suas" / "suas.json")):
        if songs and path.exists():
            items = json.loads(path.read_text(encoding="utf-8"))
            items = [it for it in items if allowed(path.parent.name, it["id"])]
            html = html.replace(marker, json.dumps(items, ensure_ascii=False), 1)
    html = html.replace("<head>", '<head>\n<script>window.BADRUMS_APP = true;</script>\n<script src="/app.js"></script>', 1)
    (WWW / "index.html").write_text(html, encoding="utf-8")
    keep.add(WWW / "index.html")
    put(PAINEL / "app.js", "app.js")
    put(PAINEL / "kit3d.js", "kit3d.js")
    put(PAINEL / "ambiente.js", "ambiente.js")
    for f in (PAINEL / "logo").glob("*.png"):
        put(f, f"logo/{f.name}")

    # instrumentos da banda (json), kits de bateria (wav), texturas e fotos 360° do 3D
    for f in SOUNDS.glob("*.json"):
        put(f, f"sounds/{f.name}")
    import kits as kitlist
    available = kitlist.available()
    for name in available:
        if name != "padrao":
            for f in (SOUNDS / "kits" / name).glob("*.wav"):
                put(f, f"kits/{name}/{f.name}")
    for f in (SOUNDS / "tex").glob("*/*.jpg"):
        put(f, f"tex/{f.parent.name}/{f.name}")
    for f in [*(SOUNDS / "hdri").glob("*.hdr"), *(SOUNDS / "hdri").glob("*.jpg")]:   # fotos 360° e miniaturas
        put(f, f"hdri/{f.name}")

    # músicas: só a banda, a bateria e as fotos de cada uma (o MP3 original e os uploads ficam no PC)
    if songs:
        for base in ("catalogo", "suas"):
            for d in sorted(p for p in (SOUNDS / base).iterdir() if p.is_dir() and p.name not in ("src", "upload") and allowed(base, p.name)):
                for f in d.iterdir():
                    if f.name in ("banda.ogg", "bateria.ogg"):
                        if m4a:
                            dst = WWW / base / d.name / f.with_suffix(".m4a").name
                            keep.add(dst)
                            to_m4a(f, dst)
                        else:
                            put(f, f"{base}/{d.name}/{f.name}")
                    elif f.name in ("capa.jpg", "artista.jpg"):
                        put(f, f"{base}/{d.name}/{f.name}")

    conf = {
        "cfg": read_json(ROOT / "config.json", {}),
        "presets": read_json(ROOT / "presets.json", {}),
        "progress": read_json(ROOT / "progress.json", {}),
        "kits": [{"id": k, "name": n, "desc": d} for k, (n, d) in available.items() if k != "padrao"],
        "songExt": "m4a" if m4a else "ogg",
    }
    (WWW / "app-config.json").write_text(json.dumps(conf, ensure_ascii=False), encoding="utf-8")
    keep.add(WWW / "app-config.json")

    # tira o que sobrou de uma montagem anterior (música apagada, kit removido...)
    for f in list(WWW.rglob("*")):
        if f.is_file() and f not in keep:
            f.unlink()
    for d in sorted((p for p in WWW.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(d.iterdir()):
            d.rmdir()
    size = sum(f.stat().st_size for f in WWW.rglob("*") if f.is_file())
    print(f"{WWW} pronto: {len(keep)} arquivos, {size / 1e6:.0f} MB")


def make_ipa(shell):
    """Copia a casca e põe a pasta www dentro de Payload/<App>.app/."""
    target = OUT / f"{APP_NAME}.ipa"
    with zipfile.ZipFile(shell) as src:
        names = src.namelist()
        app_dir = next((n.split("/")[0] + "/" + n.split("/")[1] for n in names
                        if n.startswith("Payload/") and n.split("/")[1].endswith(".app")), None)
        if not app_dir:
            sys.exit("a casca não parece um .ipa (falta Payload/<nome>.app)")
        with zipfile.ZipFile(target, "w") as dst:
            for info in src.infolist():
                if info.filename.startswith(app_dir + "/www/"):
                    continue
                data = src.read(info.filename)
                if info.filename == app_dir + "/Info.plist":   # nome embaixo do ícone (vale mesmo com casca antiga)
                    plist = plistlib.loads(data)
                    plist["CFBundleDisplayName"] = APP_NAME
                    # ícone novo: sem CFBundleIconName o iOS usa os PNG soltos (que trocamos abaixo) e não o Assets.car da casca
                    for key in ("CFBundleIcons", "CFBundleIcons~ipad"):
                        plist.get(key, {}).get("CFBundlePrimaryIcon", {}).pop("CFBundleIconName", None)
                    data = plistlib.dumps(plist, fmt=plistlib.FMT_BINARY)
                m = re.search(r"AppIcon(\d+)x\d+@(\d)x", info.filename)
                if m and info.filename.endswith(".png"):
                    buf = io.BytesIO()
                    icone(int(m.group(1)) * int(m.group(2))).save(buf, "PNG")
                    data = buf.getvalue()
                dst.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
            for f in sorted(WWW.rglob("*")):
                if f.is_file():
                    packed = f.suffix in (".m4a", ".ogg", ".jpg", ".hdr", ".wav")   # já comprimidos ou grandes: guarda direto
                    dst.write(f, f"{app_dir}/www/{f.relative_to(WWW).as_posix()}",
                              compress_type=zipfile.ZIP_STORED if packed else zipfile.ZIP_DEFLATED)
    print(f"pronto: {target} ({target.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--casca", type=Path, help="o .ipa sem arquivos (baixado do GitHub Actions)")
    ap.add_argument("--sem-musicas", action="store_true")
    ap.add_argument("--ogg", action="store_true")
    a = ap.parse_args()
    build(songs=not a.sem_musicas, m4a=not a.ogg)
    if a.casca:
        make_ipa(a.casca)
