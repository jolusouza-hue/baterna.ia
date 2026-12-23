"""Foto do artista, capa do disco, álbum e ano das Suas músicas (busca pública do Deezer, sem conta).

Salva painel/sounds/suas/<id>/artista.jpg e capa.jpg e acrescenta album/ano no suas.json.
Só manda para o Deezer o nome da música e do artista.

Uso: .venv\\Scripts\\python.exe tools\\capas.py [--refazer]
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "painel" / "sounds" / "suas"
UA = {"User-Agent": "badrums-painel/1.0"}
# o arquivo nem sempre tem o artista na etiqueta
ARTISTA = {"back-in-black": "AC/DC"}
# disco original de cada música (a busca às vezes cai em coletânea, single ou relançamento)
DISCO = {
    "back-in-black": ("Back in Black", "1980"),
    "enter-sandman": ("Metallica", "1991"),
    "like-a-stone": ("Audioslave", "2002"),
    "como-tudo-deve-ser": ("Tamo Aí na Atividade", "2004"),
    "welcome-to-the-jungle": ("Appetite for Destruction", "1987"),
    "tudo-que-ela-gosta-de-escutar": ("Transpiração Contínua Prolongada", "1997"),
    "creep": ("Pablo Honey", "1993"),
    "tempo-perdido": ("Dois", "1986"),
    "knockin-on-heaven-s-door": ("Use Your Illusion II", "1991"),
    "have-you-ever-seen-the-rain": ("Pendulum", "1970"),
    "primeiros-erros-chove-audio-oficial-ft-kiko-zamb": ("Acústico MTV", "2000"),
    "smoke-on-the-water": ("Machine Head", "1972"),
    "bee-gees-stayin-alive-lyrics": ("Saturday Night Fever", "1977"),
    "zoio-de-lula": ("Preço Curto... Prazo Longo", "1999"),
    "michael-jackson": ("Thriller", "1982"),
    "uptown-funk-ft-bruno-mars": ("Uptown Special", "2015"),
    "should-i-stay-or-should-i-go": ("Combat Rock", "1982"),
    "hotel-california": ("Hotel California", "1976"),
    "zombie": ("No Need to Argue", "1994"),
}

# altura dos rostos na foto do artista (0 topo, 100 base): o card mostra uma faixa da foto e mira aqui
FOCO = {"back-in-black": 38, "highway-to-hell": 38, "enter-sandman": 42, "isaias-saad": 38, "like-a-stone": 28,
        "como-tudo-deve-ser": 38, "tudo-que-ela-gosta-de-escutar": 38, "yellow": 58, "welcome-to-the-jungle": 28,
        "don-t-cry": 28, "creep": 50}
FOCO["tempo-perdido"] = 30
FOCO["lembranca-boa"] = 35
FOCO["pos-nosentimento"] = 32
FOCO["meu-numero-dvd-proximo-passo"] = 30
FOCO["knockin-on-heaven-s-door"] = 28
FOCO["have-you-ever-seen-the-rain"] = 42
FOCO["end-of-beginning"] = 30
FOCO["boulevard-of-broken-dreams"] = 42
FOCO["seven-nation-army"] = 28
FOCO["fernandinho-eis-que-estou-a-porta"] = 32
FOCO["primeiros-erros-chove-audio-oficial-ft-kiko-zamb"] = 50
FOCO["smoke-on-the-water"] = 52
FOCO["bee-gees-stayin-alive-lyrics"] = 30
FOCO["it-will-rain"] = 30
FOCO["never-say-never-ft-jaden-smith"] = 30
FOCO["zoio-de-lula"] = 38
FOCO["michael-jackson"] = 30
FOCO["uptown-funk-ft-bruno-mars"] = 35
FOCO["should-i-stay-or-should-i-go"] = 30
FOCO["hotel-california"] = 55
FOCO["zombie"] = 35

# gênero de cada música (filtro da biblioteca); as novas pegam o gênero do disco no Deezer
GENERO = {
    "back-in-black": "Rock", "highway-to-hell": "Rock", "welcome-to-the-jungle": "Rock", "don-t-cry": "Rock",
    "knockin-on-heaven-s-door": "Rock", "like-a-stone": "Rock", "creep": "Rock", "have-you-ever-seen-the-rain": "Rock",
    "boulevard-of-broken-dreams": "Rock", "seven-nation-army": "Rock", "enter-sandman": "Metal",
    "yellow": "Pop", "end-of-beginning": "Pop",
    "tempo-perdido": "Rock nacional", "primeiros-erros-chove-audio-oficial-ft-kiko-zamb": "Rock nacional",
    "como-tudo-deve-ser": "Rock nacional", "tudo-que-ela-gosta-de-escutar": "Rock nacional",
    "lembranca-boa": "Sertanejo", "pos-nosentimento": "Sertanejo", "meu-numero-dvd-proximo-passo": "Sertanejo",
    "isaias-saad": "Gospel", "fernandinho-eis-que-estou-a-porta": "Gospel",
    "smoke-on-the-water": "Rock", "should-i-stay-or-should-i-go": "Rock", "hotel-california": "Rock", "zombie": "Rock",
    "zoio-de-lula": "Rock nacional", "it-will-rain": "Pop", "never-say-never-ft-jaden-smith": "Pop", "michael-jackson": "Pop",
    "bee-gees-stayin-alive-lyrics": "Funk / disco", "uptown-funk-ft-bruno-mars": "Funk / disco",
    "best-of-you": "Rock", "learn-to-fly": "Rock", "welcome-to-my-life": "Rock",
    "vicios-e-virtudes": "Rock nacional", "quando-o-sol-se-for": "Rock nacional", "mulher-de-fases": "Rock nacional",
    "postinho-de-gasolina-ao-vivo-em-goiania": "Sertanejo",
}


def sem_parenteses(t):
    return re.sub(r"\s*[\(\[][^)\]]*[\)\]]", "", t).strip()


DISCO_ID = {"bee-gees-stayin-alive-lyrics": 47880802}   # Saturday Night Fever (The Original Movie Soundtrack)


def album_certo(artist, album):
    res = get("https://api.deezer.com/search/album?q=" + urllib.parse.quote(f'artist:"{artist}" album:"{album}"')).get("data") or []
    if not res:   # a busca com campos falha quando o disco tem o nome da banda
        res = get("https://api.deezer.com/search/album?q=" + urllib.parse.quote(f"{artist} {album}")).get("data") or []
    res = [a for a in res if a["artist"]["name"].lower() == artist.lower()]
    norm = lambda x: re.sub(r"[^a-z0-9]", "", x.lower())
    exact = [a for a in res if norm(sem_parenteses(a["title"])) == norm(album)]
    if not exact:   # trilha sonora / coletânea: o disco está como "vários artistas"
        anyart = get("https://api.deezer.com/search/album?q=" + urllib.parse.quote(album)).get("data") or []
        exact = [a for a in anyart if norm(sem_parenteses(a["title"])) == norm(album)]
    return (exact or res or [None])[0]


def get(url, as_json=True):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        data = r.read()
        if as_json:
            return json.loads(data)
        if not r.headers.get("Content-Type", "").startswith("image/"):
            raise ValueError("não é imagem: " + url)
        return data


def busca(title, artist):
    q = f'artist:"{artist}" track:"{title}"' if artist else title
    res = get("https://api.deezer.com/search?q=" + urllib.parse.quote(q)).get("data") or []
    if not res and artist:
        res = get("https://api.deezer.com/search?q=" + urllib.parse.quote(f"{artist} {title}")).get("data") or []
    # prefere o disco original (não coletânea/ao vivo): o lançamento mais antigo entre os 10 primeiros
    best, best_date = None, "9999"
    for t in res[:10]:
        if artist and t["artist"]["name"].lower() != artist.lower():
            continue
        if any(w in t["album"]["title"].lower() for w in ("live", "ao vivo", "hits", "best of", "greatest", "collection", "karaoke", "tribute")):
            continue
        alb = get(f"https://api.deezer.com/album/{t['album']['id']}")
        d = alb.get("release_date") or "9999"
        if d < best_date:
            best, best_date = (t, alb), d
        time.sleep(0.15)
    return best or ((res[0], get(f"https://api.deezer.com/album/{res[0]['album']['id']}")) if res else None)


def main():
    lib_p = OUT / "suas.json"
    lib = json.loads(lib_p.read_text(encoding="utf-8"))
    for c in lib:
        if c["id"] in ARTISTA and not c.get("artist"):
            c["artist"] = ARTISTA[c["id"]]
        if c["id"] in GENERO:
            c["genre"] = GENERO[c["id"]]
        folder = OUT / c["id"]
        if (folder / "artista.jpg").exists() and c.get("album") and "--refazer" not in sys.argv:
            continue
        r = busca(c["title"], c.get("artist"))
        if not r:
            print("não achei:", c["title"])
            continue
        t, alb = r
        art = get(f"https://api.deezer.com/artist/{t['artist']['id']}")
        (folder / "artista.jpg").write_bytes(get(art["picture_xl"], False))
        c["album"] = sem_parenteses(alb["title"])
        c["year"] = (alb.get("release_date") or "")[:4]
        if c["id"] in DISCO:
            c["album"], c["year"] = DISCO[c["id"]]
            alb = (get(f"https://api.deezer.com/album/{DISCO_ID[c['id']]}") if c["id"] in DISCO_ID
                   else album_certo(c["artist"] or t["artist"]["name"], c["album"])) or alb
        (folder / "capa.jpg").write_bytes(get(alb["cover_xl"], False))
        if not c.get("artist"):
            c["artist"] = t["artist"]["name"]
        c["focus"] = FOCO.get(c["id"], 35)
        if not c.get("genre"):
            gs = (alb.get("genres") or {}).get("data") or []
            c["genre"] = gs[0]["name"] if gs else "Outros"
        print(f"{c['title']:32s} {c['artist']:20s} {c['album']} ({c['year']})  capa de: {alb['title']}")
        lib_p.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")
        time.sleep(0.3)
    lib_p.write_text(json.dumps(lib, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
