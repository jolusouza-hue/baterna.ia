"""Caixa-preta do sinal: guarda as últimas batidas e os níveis de cada pad e descobre o que está errado.

O Arduino manda, para cada pad, o maior nível a cada 25 ms ("L:") e cada batida aceita ("PAD:").
Comparando os dois dá para ver:
  - toque duplo: duas batidas no mesmo pad muito perto, a segunda bem mais fraca (o pad ainda vibrando);
  - batida perdida: o sinal subiu quase até o limiar, longe de qualquer outra batida, e não tocou;
  - batida bloqueada: o sinal passou do limiar e ainda assim não tocou (espera ou limiar que sobe depois da batida);
  - vazamento: um pad toca fraquinho junto com uma batida forte em outro;
  - força: se quase toda batida sai no máximo (127) ou quase toda sai fraca;
  - chiado: quanto o pad oscila parado (limite de quão baixo o limiar pode ir).
"""
import threading
import time
from collections import deque

import numpy as np

KEEP_S = 600           # guarda os últimos 10 minutos
KICK = 7


class Diary:
    def __init__(self):
        self.lock = threading.Lock()
        self.hits = deque(maxlen=20000)     # (t, pad, vel, peak)
        self.lvl = deque(maxlen=7 * 40 * KEEP_S)   # (t, pad, v) a cada 25 ms
        self.drops = deque(maxlen=5000)     # (t, pad, amp, other)
        self.since = time.monotonic()

    def clear(self):
        with self.lock:
            self.hits.clear()
            self.lvl.clear()
            self.drops.clear()
            self.since = time.monotonic()

    def hit(self, pad, vel, peak):
        with self.lock:
            self.hits.append((time.monotonic(), pad, vel, peak))

    def level(self, pad, v):
        with self.lock:
            self.lvl.append((time.monotonic(), pad, v))

    def drop(self, pad, amp, other):
        with self.lock:
            self.drops.append((time.monotonic(), pad, amp, other))

    def snapshot(self, minutes):
        now = time.monotonic()
        t0 = max(self.since, now - minutes * 60)
        with self.lock:
            hits = [h for h in self.hits if h[0] >= t0]
            lvl = [x for x in self.lvl if x[0] >= t0]
            drops = [d for d in self.drops if d[0] >= t0]
        return now - t0, hits, lvl, drops


def _near(times, t, before, after):
    """Há algum instante em `times` (ordenado) entre t-before e t+after?"""
    i = np.searchsorted(times, t - before)
    return i < len(times) and times[i] <= t + after


def analyze(diary, cfg, eff_thr, minutes=5):
    """eff_thr(pad) = limiar que o Arduino está usando de verdade (já com o limiar geral)."""
    secs, hits, lvl, drops = diary.snapshot(minutes)
    hits.sort()
    all_t = np.array([h[0] for h in hits])
    by_pad = {}
    for t, q, v in lvl:
        by_pad.setdefault(q, []).append((t, v))
    out = {"seconds": round(secs), "hits": len(hits), "pads": [], "suggest": []}

    for pad in range(8):
        p = cfg["pads"][pad]
        if not p.get("en"):
            continue
        mine = [h for h in hits if h[1] == pad]
        t_mine = np.array([h[0] for h in mine])
        info = {"pad": pad, "hits": len(mine), "doubles": 0, "blocked": 0, "near": 0, "drops": 0, "leaks": 0, "swallowed": 0,
                "sat": 0, "weak": 0, "issues": []}
        out["pads"].append(info)

        # ---- toque duplo: 2ª batida logo depois e bem mais fraca (o bumbo é pedal: conta o quique)
        gaps = []
        for a, b in zip(mine, mine[1:]):
            gap = (b[0] - a[0]) * 1000
            if pad == KICK:
                if gap < 90:
                    gaps.append(gap)
            elif gap < 160 and b[3] < 0.5 * a[3]:
                gaps.append(gap)
        info["doubles"] = len(gaps)

        # ---- vazamento: batida fraca neste pad junto (25 ms) com uma bem mais forte em outro
        for h in mine:
            if h[2] > 40:
                continue
            a, b = np.searchsorted(all_t, h[0] - 0.025), np.searchsorted(all_t, h[0] + 0.025)
            if any(hits[k][1] != pad and hits[k][2] >= 2 * h[2] for k in range(a, b)):
                info["leaks"] += 1
        info["drops"] = sum(1 for d in drops if d[1] == pad)

        if pad == KICK:
            if info["doubles"] >= 2:
                info["issues"].append(f"{info['doubles']} pisadas duplas: o pedal quica ao soltar.")
                out["suggest"].append({"pad": pad, "key": "rel", "from": p.get("rel", 0), "to": min(60, max(25, p.get("rel", 0) + 15)),
                                       "why": "Ignora o quique do pedal por mais tempo ao soltar."})
            info["status"] = "atencao" if info["issues"] else "ok"
            continue

        thr = eff_thr(pad)
        vels = np.array([h[2] for h in mine]) if mine else np.array([])
        peaks = np.array([h[3] for h in mine]) if mine else np.array([])
        if len(mine):
            info["sat"] = round(float(np.mean(vels >= 127)) * 100)
            info["weak"] = round(float(np.mean(vels <= 20)) * 100)

        # ---- níveis deste pad
        lv = by_pad.get(pad, [])
        d_mine = np.array(sorted(d[0] for d in drops if d[1] == pad))
        quiet = [v for t, v in lv if not _near(all_t, t, 0.5, 0.5)]
        noise = float(np.percentile(quiet, 99)) if len(quiet) > 40 else None
        info["noise"] = round(noise) if noise is not None else None
        vals = sorted(v for t, v in lv)
        info["maxlvl"] = vals[-1] if vals else 0                 # maior sinal visto (tocando ou não)
        info["above"] = sum(1 for v in vals if v >= thr)         # janelas de 25 ms acima do limiar
        info["thr"] = thr

        near_vals, blocked_gaps = [], []
        last_i = 0
        # só conta um "morro" de sinal que sai do chiado: subida (a janela anterior estava baixa) e acima do chiado parado
        floor = max(0.5 * thr, (noise + 2) if noise is not None else thr)
        prev_v = 0
        for t, v in lv:
            rising = prev_v < floor
            prev_v = v
            if v < floor or not rising:
                continue
            if _near(t_mine, t, 0.045, 0.045) or _near(d_mine, t, 0.045, 0.045):
                continue                       # é a própria batida (ou um vazamento que já foi descartado)
            # última batida deste pad antes deste instante
            while last_i + 1 < len(mine) and mine[last_i + 1][0] <= t:
                last_i += 1
            prev = mine[last_i] if mine and mine[last_i][0] <= t else None
            since_prev = (t - prev[0]) if prev else 99
            other_close = _near(all_t, t, 0.04, 0.04)
            if v >= thr:
                # passou do limiar e não tocou: forte demais para ser só o resto da vibração?
                if prev and since_prev < 0.4 and v >= 0.6 * prev[3]:
                    info["blocked"] += 1
                    blocked_gaps.append(since_prev * 1000)
                elif other_close and since_prev > 0.25:
                    # passou do limiar junto com uma batida em outro pad e não tocou: batida simultânea engolida
                    info["swallowed"] += 1
            elif since_prev > 0.25 and not other_close:
                near_vals.append(v)             # quase passou, longe de tudo: batida fraca perdida
        info["near"] = len(near_vals)

        # ---- quanto tempo o pad fica vibrando depois de uma batida (acima de metade do limiar)
        rings = []
        lv_t = np.array([t for t, v in lv])
        lv_v = np.array([v for t, v in lv])
        ring_lvl = max(0.5 * thr, (noise + 2) if noise is not None else 0.5 * thr)
        for h in mine[-60:]:
            i = np.searchsorted(lv_t, h[0])
            j = i
            while j < len(lv_t) and lv_t[j] - h[0] < 0.6 and lv_v[j] >= ring_lvl:
                j += 1
            rings.append((lv_t[j - 1] - h[0]) * 1000 if j > i else 0)
        info["ring_ms"] = round(float(np.median(rings))) if rings else None

        # ---------- o que fazer ----------
        n = max(1, len(mine))
        sens = cfg.get("sens", 100) / 100
        to_cfg_thr = lambda eff: max(5, round(eff / sens))
        if info["doubles"] >= 2 and info["doubles"] / n >= 0.03:
            new = int(min(100, max(p["mask"] + 10, np.percentile(gaps, 90) + 15)))
            info["issues"].append(f"{info['doubles']} toques duplos (a 2ª batida vem ~{round(np.median(gaps))} ms depois, mais fraca).")
            out["suggest"].append({"pad": pad, "key": "mask", "from": p["mask"], "to": new,
                                   "why": "Espera mais depois de cada batida, até o pad parar de vibrar."})
        elif info["blocked"] >= 2:
            info["issues"].append(f"{info['blocked']} batidas fortes ignoradas logo depois de outra (~{round(np.median(blocked_gaps))} ms).")
            if p.get("decay", 5) > 3:
                out["suggest"].append({"pad": pad, "key": "decay", "from": p["decay"], "to": max(2, p["decay"] - 2),
                                       "why": "Depois de uma batida o limiar sobe e demora para baixar; assim ele baixa mais rápido."})
            elif min(blocked_gaps) < p["mask"]:
                out["suggest"].append({"pad": pad, "key": "mask", "from": p["mask"], "to": max(15, int(min(blocked_gaps) - 8)),
                                       "why": "A espera depois de cada batida engole batidas rápidas."})
        if info["near"] >= 3 and info["near"] / n >= 0.05:
            floor = (noise * 1.6 + 2) if noise is not None else thr * 0.6
            target = max(floor, float(np.percentile(near_vals, 25)) * 0.9)
            if target < thr - 1:
                info["issues"].append(f"{info['near']} batidas fracas que quase passaram e não tocaram.")
                out["suggest"].append({"pad": pad, "key": "thr", "from": p["thr"], "to": to_cfg_thr(target),
                                       "why": "Limiar mais baixo para pegar as batidas fracas (ainda acima do chiado)."})
            else:
                info["issues"].append(f"{info['near']} batidas fracas perdidas, mas o chiado do pad não deixa baixar o limiar: confira o piezo e o cabo.")
        if noise is not None and noise >= 0.75 * thr:
            info["issues"].append(f"Parado, o pad oscila até {round(noise)} (limiar {thr}): pode disparar sozinho.")
            out["suggest"].append({"pad": pad, "key": "thr", "from": p["thr"], "to": to_cfg_thr(noise * 1.6 + 2),
                                   "why": "Limiar acima do chiado do pad parado."})
        if len(mine) >= 15:
            p90 = float(np.percentile(peaks, 90))
            ok_max = max(p90, thr + 15)
            if info["sat"] >= 30 or info["weak"] >= 40 or abs(p["max"] - ok_max) > 0.35 * ok_max:
                what = ("quase toda batida sai no máximo" if info["sat"] >= 30 else
                        "quase toda batida sai fraca" if info["weak"] >= 40 else "a força não usa a faixa toda")
                info["issues"].append(f"Força: {what} ({info['sat']}% no máximo, {info['weak']}% bem fracas).")
                out["suggest"].append({"pad": pad, "key": "max", "from": p["max"], "to": int(round(ok_max)),
                                       "why": "Ajusta a força máxima ao quanto você bate: só as batidas mais fortes chegam no 127."})
            if np.percentile(peaks, 90) < 4 * thr:
                info["issues"].append("Sinal fraco: até as batidas fortes ficam perto do limiar. Piezo mal colado, longe do centro ou cabo ruim.")
        if info["swallowed"] >= 2:
            info["issues"].append(f"{info['swallowed']} batidas que passaram do limiar junto com outro pad e não tocaram (batida simultânea engolida).")
        if info["leaks"] >= 3 and info["leaks"] / n >= 0.1:
            info["issues"].append(f"{info['leaks']} toques fraquinhos junto com batidas em outro pad (vazamento).")
        if info["ring_ms"] is not None and info["ring_ms"] > p["mask"] + 40:
            info["issues"].append(f"Fica vibrando ~{info['ring_ms']} ms depois de cada batida: piezo solto ou pad sem espuma.")

        bad = sum(1 for s in out["suggest"] if s["pad"] == pad)
        info["status"] = "ruim" if bad >= 2 else "atencao" if info["issues"] else "ok"
    return out
