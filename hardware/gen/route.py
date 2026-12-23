"""Roteador em grade (A*) para a placa do Badrums: 2 camadas, trilhas de 0,3 mm e vias.

Rodar com o Python do KiCad depois de make_board.py:
  "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe" hardware\\gen\\route.py
Lê hardware/badrums.kicad_pcb, apaga as trilhas antigas, roteia todas as redes,
cria os planos de terra nas duas camadas e salva no mesmo arquivo.
"""
import heapq
import math
import os
import sys

import numpy as np
import pcbnew

HW = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(HW, "badrums.kicad_pcb")

G = 0.15                # passo da grade (mm)
TRACK = 0.3             # largura da trilha
CLEAR = 0.2             # isolação mínima
VIA_D, VIA_DRILL = 0.7, 0.35
EDGE = 0.6              # distância mínima da borda
VIA_COST = 12.0
MAX_EXPAND = 900_000

MM = pcbnew.FromMM
TOM = pcbnew.ToMM
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)

board = pcbnew.LoadBoard(PCB)
bb = board.GetBoardEdgesBoundingBox()
X0, Y0 = TOM(bb.GetX()), TOM(bb.GetY())
NX = int(math.ceil(TOM(bb.GetWidth()) / G)) + 1
NY = int(math.ceil(TOM(bb.GetHeight()) / G)) + 1

HARD = -1
# keep[l]: dono de cada célula para o CENTRO de uma trilha (0 livre, n rede, -1 bloqueada)
# vkeep[l]: o mesmo para o centro de uma via (raio maior)
keep = [np.zeros((NY, NX), np.int32) for _ in LAYERS]
vkeep = [np.zeros((NY, NX), np.int32) for _ in LAYERS]
core = [np.zeros((NY, NX), np.int32) for _ in LAYERS]      # cobre dos pads: id do pad (+1)


def disk(r_cells):
    r = int(math.ceil(r_cells))
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1]
    m = xs * xs + ys * ys <= r_cells * r_cells + 1e-9
    return list(zip(ys[m].tolist(), xs[m].tolist()))


# +1 célula de folga nos pads (o cobre do pad é amostrado no centro das células) e +0,5 nas trilhas
R_TRACK_KEEP = (TRACK / 2 + CLEAR + TRACK / 2) / G + 0.5     # centro de trilha até centro de outra trilha
R_PAD_TRACK = (CLEAR + TRACK / 2) / G + 1.0                   # borda de cobre até centro de trilha
R_PAD_VIA = (CLEAR + VIA_D / 2) / G + 1.0                     # borda de cobre até centro de via
R_TRACK_VIA = (TRACK / 2 + CLEAR + VIA_D / 2) / G + 0.5
R_VIA_TRACK = (VIA_D / 2 + CLEAR + TRACK / 2) / G + 0.5
R_VIA_VIA = (VIA_D + CLEAR) / G + 0.5
HOLE_CLEAR = 0.3        # furo sem cobre até trilha
OFF = {r: disk(r) for r in (R_TRACK_KEEP, R_PAD_TRACK, R_PAD_VIA, R_TRACK_VIA, R_VIA_TRACK, R_VIA_VIA)}


def cell(xmm, ymm):
    return int(round((ymm - Y0) / G)), int(round((xmm - X0) / G))


def mm_of(iy, ix):
    return X0 + ix * G, Y0 + iy * G


def stamp(arr, cells, radius, owner):
    """Marca o entorno das células: livre vira owner; dono diferente vira bloqueado."""
    offs = OFF[radius]
    ys = np.array([c[0] for c in cells])
    xs = np.array([c[1] for c in cells])
    for dy, dx in offs:
        yy, xx = ys + dy, xs + dx
        ok = (yy >= 0) & (yy < NY) & (xx >= 0) & (xx < NX)
        yy, xx = yy[ok], xx[ok]
        cur = arr[yy, xx]
        arr[yy, xx] = np.where(cur == 0, owner, np.where(cur == owner, owner, HARD))


def hard_disk(xmm, ymm, rmm, layers=(0, 1)):
    cy, cx = cell(xmm, ymm)
    r = rmm / G
    for dy, dx in disk(r):
        y, x = cy + dy, cx + dx
        if 0 <= y < NY and 0 <= x < NX:
            for l in layers:
                keep[l][y, x] = HARD
                vkeep[l][y, x] = HARD


# --- borda da placa ---
edge_cells = int(math.ceil((EDGE + TRACK / 2) / G))
for arr in keep + vkeep:
    arr[:edge_cells, :] = HARD
    arr[-edge_cells:, :] = HARD
    arr[:, :edge_cells] = HARD
    arr[:, -edge_cells:] = HARD
vedge = int(math.ceil((EDGE + VIA_D / 2) / G))
for arr in vkeep:
    arr[:vedge, :] = HARD
    arr[-vedge:, :] = HARD
    arr[:, :vedge] = HARD
    arr[:, -vedge:] = HARD

# --- pads ---
pads = []
for fp in board.GetFootprints():
    for p in fp.Pads():
        pads.append(p)

pad_cells = {}      # id -> {layer: [cells]}
pad_net = {}
for pid, p in enumerate(pads, start=1):
    netcode = p.GetNetCode()
    attr = p.GetAttribute()
    if attr == pcbnew.PAD_ATTRIB_NPTH:
        r = TOM(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2
        pos = p.GetPosition()
        hard_disk(TOM(pos.x), TOM(pos.y), r + HOLE_CLEAR + TRACK / 2 + G)
        continue
    layers = [i for i, L in enumerate(LAYERS) if p.IsOnLayer(L)]
    owner = netcode if netcode > 0 else HARD
    pad_cells[pid] = {}
    pad_net[pid] = netcode
    for l in layers:
        poly = p.GetEffectivePolygon(LAYERS[l])
        pbb = p.GetBoundingBox()
        y0, x0 = cell(TOM(pbb.GetX()), TOM(pbb.GetY()))
        y1, x1 = cell(TOM(pbb.GetRight()), TOM(pbb.GetBottom()))
        cells = []
        for iy in range(max(0, y0 - 1), min(NY, y1 + 2)):
            for ix in range(max(0, x0 - 1), min(NX, x1 + 2)):
                xm, ym = mm_of(iy, ix)
                if poly.Contains(pcbnew.VECTOR2I(MM(xm), MM(ym))):
                    cells.append((iy, ix))
        if not cells:
            pos = p.GetPosition()
            cells = [cell(TOM(pos.x), TOM(pos.y))]
        stamp(keep[l], cells, R_PAD_TRACK, owner)
        stamp(vkeep[l], cells, R_PAD_VIA, owner)
        for (iy, ix) in cells:
            core[l][iy, ix] = pid
        pad_cells[pid][l] = cells
    if attr == pcbnew.PAD_ATTRIB_PTH:
        # o furo do pad bloqueia vias de outras redes nas duas camadas
        pass

# os núcleos de cobre do próprio pad sempre pertencem à rede dele
for l in (0, 1):
    for pid, by_layer in pad_cells.items():
        if l in by_layer and pad_net[pid] > 0:
            for (iy, ix) in by_layer[l]:
                keep[l][iy, ix] = pad_net[pid]
                vkeep[l][iy, ix] = pad_net[pid]

# --- apaga trilhas antigas ---
for t in list(board.GetTracks()):
    board.Remove(t)
for z in list(board.Zones()):
    board.Remove(z)

DIRS = [(0, 1, 1.0), (0, -1, 1.0), (1, 0, 1.0), (-1, 0, 1.0),
        (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]


def tht_free_switch(netcode):
    """Células onde a troca de camada é de graça (dentro de pad PTH da própria rede)."""
    s = set()
    for pid, by_layer in pad_cells.items():
        if pad_net[pid] == netcode and 0 in by_layer and 1 in by_layer:
            s.update(by_layer[0])
    return s


def astar(netcode, sources, target_pid, free_switch):
    tgt = pad_cells[target_pid]
    tgt_set = {(l, c[0], c[1]) for l, cs in tgt.items() for c in cs}
    ty = sum(c[0] for cs in tgt.values() for c in cs) / sum(len(cs) for cs in tgt.values())
    tx = sum(c[1] for cs in tgt.values() for c in cs) / sum(len(cs) for cs in tgt.values())

    def h(y, x):
        dy, dx = abs(y - ty), abs(x - tx)
        return (dx + dy) + (1.414 - 2) * min(dx, dy)

    openh = []
    best = {}
    parent = {}
    for s in sources:
        best[s] = 0.0
        parent[s] = None
        heapq.heappush(openh, (h(s[1], s[2]), 0.0, s))
    expanded = 0
    while openh:
        f, g, node = heapq.heappop(openh)
        if best.get(node, 1e18) < g - 1e-9:
            continue
        if node in tgt_set:
            path = []
            while node is not None:
                path.append(node)
                node = parent[node]
            return path[::-1]
        expanded += 1
        if expanded > MAX_EXPAND:
            return None
        l, y, x = node
        ka = keep[l]
        for dy, dx, c in DIRS:
            ny, nx = y + dy, x + dx
            if not (0 <= ny < NY and 0 <= nx < NX):
                continue
            o = ka[ny, nx]
            if o != 0 and o != netcode:
                continue
            if dy and dx:      # diagonal: as duas células ao lado também precisam estar livres
                o1, o2 = ka[y, nx], ka[ny, x]
                if (o1 != 0 and o1 != netcode) or (o2 != 0 and o2 != netcode):
                    continue
            nn = (l, ny, nx)
            ng = g + c
            if ng < best.get(nn, 1e18):
                best[nn] = ng
                parent[nn] = node
                heapq.heappush(openh, (ng + h(ny, nx), ng, nn))
        # troca de camada
        ol = 1 - l
        if (y, x) in free_switch:
            cost = 0.5
        else:
            v0, v1 = vkeep[0][y, x], vkeep[1][y, x]
            if (v0 != 0 and v0 != netcode) or (v1 != 0 and v1 != netcode):
                continue
            o = keep[ol][y, x]
            if o != 0 and o != netcode:
                continue
            cost = VIA_COST
        nn = (ol, y, x)
        ng = g + cost
        if ng < best.get(nn, 1e18):
            best[nn] = ng
            parent[nn] = node
            heapq.heappush(openh, (ng + h(y, x), ng, nn))
    return None


tracks_out = []    # (layer, (x0,y0), (x1,y1), netcode)
vias_out = []      # ((x,y), netcode)


def commit(path, netcode, free_switch, tree):
    # copper das trilhas e vias nos mapas
    by_layer = {0: [], 1: []}
    via_cells = []
    for i, (l, y, x) in enumerate(path):
        by_layer[l].append((y, x))
        tree.add((l, y, x))
        if i and path[i - 1][0] != l and (y, x) not in free_switch:
            via_cells.append((y, x))
    for l in (0, 1):
        if by_layer[l]:
            stamp(keep[l], by_layer[l], R_TRACK_KEEP, netcode)
            stamp(vkeep[l], by_layer[l], R_TRACK_VIA, netcode)
    if via_cells:
        for l in (0, 1):
            stamp(keep[l], via_cells, R_VIA_TRACK, netcode)
            stamp(vkeep[l], via_cells, R_VIA_VIA, netcode)
            for (y, x) in via_cells:
                tree.add((l, y, x))
    # segmentos: junta células seguidas na mesma direção
    run = [path[0]]
    for node in path[1:]:
        if node[0] != run[-1][0]:
            emit(run, netcode)
            if (node[1], node[2]) not in free_switch:
                vias_out.append((mm_of(node[1], node[2]), netcode))
            run = [node]
            continue
        if len(run) >= 2:
            d0 = (run[-1][1] - run[-2][1], run[-1][2] - run[-2][2])
            d1 = (node[1] - run[-1][1], node[2] - run[-1][2])
            if d0 != d1:
                emit(run, netcode)
                run = [run[-1]]
        run.append(node)
    emit(run, netcode)


def emit(run, netcode):
    if len(run) < 2:
        return
    l = run[0][0]
    a = mm_of(run[0][1], run[0][2])
    b = mm_of(run[-1][1], run[-1][2])
    tracks_out.append((l, a, b, netcode))


def route_net(netcode, name):
    pids = [pid for pid in pad_cells if pad_net[pid] == netcode]
    if len(pids) < 2:
        return True
    free_switch = tht_free_switch(netcode)

    def center(pid):
        cs = [c for cs in pad_cells[pid].values() for c in cs]
        return (sum(c[0] for c in cs) / len(cs), sum(c[1] for c in cs) / len(cs))

    # começa pelo pad mais afastado de todos (pino do Arduino ou jack), conecta o mais próximo da árvore
    connected = [pids[0]]
    tree = {(l, c[0], c[1]) for l, cs in pad_cells[pids[0]].items() for c in cs}
    left = pids[1:]
    ok = True
    while left:
        tc = [center(p) for p in connected]
        left.sort(key=lambda p: min(math.hypot(center(p)[0] - a[0], center(p)[1] - a[1]) for a in tc))
        target = left.pop(0)
        path = astar(netcode, list(tree), target, free_switch)
        if path is None:
            print(f"  FALHOU: {name} até o pad {pads[target - 1].GetParentFootprint().GetReference()}"
                  f".{pads[target - 1].GetNumber()}")
            ok = False
            continue
        commit(path, netcode, free_switch, tree)
        for l, cs in pad_cells[target].items():
            for c in cs:
                tree.add((l, c[0], c[1]))
        connected.append(target)
    return ok


def net_span(netcode):
    pts = [pads[pid - 1].GetPosition() for pid in pad_cells if pad_net[pid] == netcode]
    if len(pts) < 2:
        return 0
    xs = [TOM(p.x) for p in pts]
    ys = [TOM(p.y) for p in pts]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def main():
    names = {n.GetNetCode(): n.GetNetname() for n in board.GetNetInfo().NetsByNetcode().values() if n.GetNetCode() > 0}
    # --first REDE1,REDE2: redes que falharam numa rodada anterior entram logo depois do +5V
    first = []
    if "--first" in sys.argv:
        first = sys.argv[sys.argv.index("--first") + 1].split(",")
    order = sorted((c for c in names if names[c] not in ("GND",)),
                   key=lambda c: (names[c] != "+5V", names[c] not in first, net_span(c)))
    order.append([c for c in names if names[c] == "GND"][0])
    failed = []
    for c in order:
        print("roteando", names[c], f"({net_span(c):.0f} mm)")
        sys.stdout.flush()
        if not route_net(c, names[c]):
            failed.append(names[c])

    for (l, a, b, netcode) in tracks_out:
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(b[0]), MM(b[1])))
        t.SetWidth(MM(TRACK))
        t.SetLayer(LAYERS[l])
        t.SetNetCode(netcode)
        board.Add(t)
    for (pos, netcode) in vias_out:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(MM(pos[0]), MM(pos[1])))
        v.SetWidth(MM(VIA_D))
        v.SetDrill(MM(VIA_DRILL))
        v.SetNetCode(netcode)
        board.Add(v)

    gnd = board.GetNetInfo().GetNetItem("GND")
    for L in LAYERS:
        z = pcbnew.ZONE(board)
        z.SetLayer(L)
        z.SetNet(gnd)
        z.SetLocalClearance(MM(0.3))
        z.SetMinThickness(MM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        poly = z.Outline()
        poly.NewOutline()
        w, h = TOM(bb.GetWidth()), TOM(bb.GetHeight())
        for (px, py) in ((0.3, 0.3), (w - 0.3, 0.3), (w - 0.3, h - 0.3), (0.3, h - 0.3)):
            poly.Append(MM(X0 + px), MM(Y0 + py))
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(PCB)
    print(f"trilhas: {len(tracks_out)}  vias: {len(vias_out)}")
    print("FALHAS:", failed if failed else "nenhuma")


main()
