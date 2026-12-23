"""Gera a placa do Badrums (shield para Arduino Leonardo com 9 jacks P10).

Rodar com o Python do KiCad:
  "%LOCALAPPDATA%\\Programs\\KiCad\\10.0\\bin\\python.exe" hardware\\gen\\make_board.py [--route]

Posiciona as peças e liga as redes em hardware/badrums.kicad_pcb (sem trilhas).
Depois rode route.py (trilhas e planos de terra) e jlc_files.py (arquivos da fábrica).
"""
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.dirname(HERE)
KICAD_FP = os.path.join(os.environ["LOCALAPPDATA"], "Programs", "KiCad", "10.0", "share", "kicad", "footprints")
LOCAL_FP = os.path.join(HW, "lib", "badrums.pretty")
PCB = os.path.join(HW, "badrums.kicad_pcb")

MM = pcbnew.FromMM
W, H = 100.0, 100.0          # tamanho da placa (até 100 x 100 a fábrica cobra o preço mais barato)
FLANGE = 12.5                # da origem do jack até a face do flange, que fica na borda da placa
P0 = (30.0, 95.0)            # pino 1 do conector de força do Arduino (NC)

# Peças da JLCPCB / LCSC
LCSC = {"1M": "C22935", "10k": "C25804", "0R": "C21189", "1N4148W": "C81598",
        "JACK": "C2884927", "H6": "C492405", "H8": "C492407", "H10": "C492409"}

# Jacks: (rótulo, rede da ponta, rede do anel, borda, posição ao longo da borda, onde fica o circuito)
# 5 na borda de cima (da esquerda para a direita) e 4 na borda da direita (de cima para baixo).
# Pino do jack PJ-623A3: 1 = corpo (terra), 2 = ponta, 3 = anel.
JACKS = [
    ("CAIXA", "CAIXA", "CAIXA_R", "top", 10.0, (4.4, 31.5)),
    ("TOM 1", "TOM1", None, "top", 26.0, (20.4, 31.5)),
    ("TOM 2", "TOM2", None, "top", 42.0, (36.4, 31.5)),
    ("SURDO", "SURDO", None, "top", 58.0, (52.4, 31.5)),
    ("CHIMBAL", "CHIMBAL", None, "top", 74.0, (68.4, 31.5)),
    ("CRASH", "CRASH", "CRASH_R", "right", 40.0, (54.0, 52.0)),
    ("RIDE", "RIDE", "RIDE_R", "right", 56.0, (54.0, 64.5)),
    ("BUMBO", "KICK_T", "KICK_R", "right", 72.0, None),
    ("PEDAL HH", "HH_T", "HH_R", "right", 88.0, (58.0, 80.0)),
]
ROW = 5.0                    # distância entre a linha da ponta e a do anel / dos resistores de 0 ohm

# Pino do Arduino de cada rede (ADC_* = depois do resistor de 10k)
ARDUINO = {
    "A0": "ADC_CAIXA", "A1": "ADC_TOM1", "A2": "ADC_TOM2", "A3": "ADC_SURDO", "A4": "ADC_CHIMBAL",
    "A5": "ADC_CRASH", "D4": "ADC_RIDE", "D6": "ADC_CAIXA_R", "D10": "ADC_CRASH_R", "D12": "ADC_RIDE_R",
    "D7": "KICK_T", "D3": "KICK_R", "D8": "HH_T", "D9": "HH_R",
    "5V": "+5V", "GND": "GND",
    "D0": "EXP_D0", "D1": "EXP_D1", "D2": "EXP_D2", "D5": "EXP_D5", "D11": "EXP_D11", "D13": "EXP_D13",
}

board = pcbnew.BOARD()
nets = {}


def net(name):
    if name not in nets:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n
    return nets[name]


def load(lib, name):
    path = LOCAL_FP if lib == "badrums" else os.path.join(KICAD_FP, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit(f"footprint não encontrado: {lib}:{name}")
    return fp


def place(lib, name, ref, value, x, y, rot=0, lcsc=None, bottom=False, dnp=False):
    fp = load(lib, name)
    fp.SetReference(ref)
    fp.SetValue(value)
    board.Add(fp)
    if bottom:
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    if lcsc:
        fp.SetField("LCSC", lcsc)
        fp.GetField("LCSC").SetVisible(False)
    fp.Value().SetVisible(False)
    if dnp:
        fp.SetDNP(True)
        fp.SetExcludedFromBOM(True)
        fp.SetExcludedFromPosFiles(True)
    fp.Reference().SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
    fp.Reference().SetTextThickness(MM(0.12))
    if lib in ("Resistor_SMD", "Diode_SMD"):
        fp.Reference().SetVisible(False)      # sem espaço para os nomes; a montagem usa o arquivo de posições
    if lib == "badrums":
        # tira o desenho do jack que fica para fora da placa (rosca e flange)
        for item in list(fp.GraphicalItems()):
            b = item.GetBoundingBox()
            if item.GetLayer() == pcbnew.F_SilkS and (b.GetTop() < MM(0.5) or b.GetRight() > MM(W - 0.5)):
                item.SetLayer(pcbnew.F_Fab)
    return fp


def connect(fp, pad_number, name):
    hits = [p for p in fp.Pads() if p.GetNumber() == str(pad_number)]
    if not hits:
        raise SystemExit(f"{fp.GetReference()} não tem o pad {pad_number}")
    for p in hits:
        p.SetNet(net(name))


counters = {"R": 0, "D": 0}


def ref(kind):
    counters[kind] += 1
    return f"{kind}{counters[kind]}"


def resistor(value, x, y, a, b, dnp=False, rot=90):
    fp = place("Resistor_SMD", "R_0603_1608Metric", ref("R"), value, x, y, rot, LCSC[value], dnp=dnp)
    connect(fp, 1, a)
    connect(fp, 2, b)
    return fp


def diode(x, y, anode, cathode, rot=90):
    # D_SOD-123F do KiCad: pad 1 = catodo (faixa), pad 2 = anodo
    fp = place("Diode_SMD", "D_SOD-123F", ref("D"), "1N4148W", x, y, rot, LCSC["1N4148W"])
    connect(fp, 1, cathode)
    connect(fp, 2, anode)
    return fp


def protection(x, y, name):
    """Mesmo circuito da protoboard: 1M para o terra, 10k em série e dois diodos limitando entre 0 e 5 V."""
    sig, adc = "SIG_" + name, "ADC_" + name
    resistor("1M", x, y, sig, "GND")
    resistor("10k", x + 2.6, y, sig, adc)
    diode(x + 5.4, y, "GND", adc)        # diodo B: faixa no sinal, outra ponta no terra
    diode(x + 8.6, y, adc, "+5V")        # diodo A: faixa no 5 V


def silk_text(text, x, y, size=1.3, layer=pcbnew.F_SilkS, thick=0.22, angle=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    if angle:
        t.SetTextAngleDegrees(angle)
    t.SetLayer(layer)
    t.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    t.SetTextSize(pcbnew.VECTOR2I(MM(size), MM(size)))
    t.SetTextThickness(MM(thick))
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)


def edge_rect(x0, y0, x1, y1):
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay)))
        s.SetEnd(pcbnew.VECTOR2I(MM(bx), MM(by)))
        s.SetWidth(MM(0.1))
        board.Add(s)


def fab_rect(x0, y0, x1, y1, layer):
    for (ax, ay, bx, by) in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(layer)
        s.SetStart(pcbnew.VECTOR2I(MM(ax), MM(ay)))
        s.SetEnd(pcbnew.VECTOR2I(MM(bx), MM(by)))
        s.SetWidth(MM(0.15))
        board.Add(s)


def header(n, x, y, names, lcsc, ref_name, dnp=False, bottom=False):
    # Barras do Arduino ficam com o corpo em cima e os pinos atravessando para baixo (como um shield de fábrica):
    # assim a JLCPCB solda junto com os jacks, na montagem só do lado de cima.
    """Barra de pinos; os pads recebem as redes pela posição (pino 1 em x, os outros para a direita)."""
    fp = place("Connector_PinHeader_2.54mm", f"PinHeader_1x{n:02d}_P2.54mm_Vertical", ref_name, f"1x{n}",
               x, y, 0, lcsc, bottom=bottom, dnp=dnp)
    # gira até o pino 2 ficar à direita do pino 1
    for rot in (0, 90, 180, 270):
        fp.SetOrientationDegrees(rot)
        fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        pads = {p.GetNumber(): p for p in fp.Pads()}
        p1, p2 = pads["1"].GetPosition(), pads["2"].GetPosition()
        if p2.x - p1.x > MM(2) and abs(p2.y - p1.y) < MM(0.1):
            break
    # ajusta para o pino 1 cair exatamente em (x, y)
    p1 = {p.GetNumber(): p for p in fp.Pads()}["1"].GetPosition()
    fp.Move(pcbnew.VECTOR2I(MM(x) - p1.x, MM(y) - p1.y))
    if bottom or not dnp:
        fp.Reference().SetVisible(False)     # sem espaço para o nome em cima das barras
    for i, name in enumerate(names, start=1):
        if name:
            connect(fp, i, name)
    return fp


def arduino_net(pin):
    return ARDUINO.get(pin)


def build():
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    ds.m_TrackMinWidth = MM(0.2)
    ds.m_MinClearance = MM(0.2)
    ds.m_ViasMinSize = MM(0.6)
    ds.m_MinThroughDrill = MM(0.3)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(MM(0.3))
    nc.SetClearance(MM(0.2))
    nc.SetViaDiameter(MM(0.7))
    nc.SetViaDrill(MM(0.35))

    edge_rect(0, 0, W, H)

    # --- jacks e circuitos de cada entrada ---
    for i, (label, tip, ring, edge, pos, circ) in enumerate(JACKS):
        if edge == "top":       # rosca para cima
            j = place("badrums", "AUDIO-TH_XKB_PJ-623A3-G", f"J{i + 1}", "PJ-623A3-G", pos, FLANGE, 270, LCSC["JACK"])
            silk_text(label, pos, 28.3, 1.2, thick=0.2)
        else:                   # rosca para a direita
            j = place("badrums", "AUDIO-TH_XKB_PJ-623A3-G", f"J{i + 1}", "PJ-623A3-G", W - FLANGE, pos, 180,
                      LCSC["JACK"])
            silk_text(label, 71.8, max(pos, 43.0), 1.2, thick=0.2, angle=90)
        connect(j, 1, "GND")
        if circ is None:        # bumbo: chave direto no Arduino
            connect(j, 2, tip)
            connect(j, 3, ring)
            continue
        x0, y0 = circ
        if tip == "HH_T":                                    # pedal do chimbal: chave ou pedal de expressão
            connect(j, 2, tip)
            connect(j, 3, ring)
            resistor("10k", x0, y0, "+5V", tip)
            resistor("10k", x0 + 3, y0, "+5V", ring)
        elif ring:                                           # pad de duas zonas: ponta e anel com circuito próprio
            connect(j, 2, "SIG_" + tip)
            connect(j, 3, "SIG_" + ring)
            protection(x0, y0, tip)
            protection(x0, y0 + ROW, ring)
        else:                                                # uma zona: escolha da ponta por resistor de 0 ohm
            connect(j, 2, "TIPA_" + tip)
            connect(j, 3, "TIPB_" + tip)
            resistor("0R", x0 + 0.5, y0 + ROW, "TIPA_" + tip, "SIG_" + tip)
            resistor("0R", x0 + 3.5, y0 + ROW, "TIPB_" + tip, "SIG_" + tip, dnp=True)
            protection(x0, y0, tip)

    # --- Arduino (Uno R3 / Leonardo): barras de pinos com o corpo em cima e os pinos para baixo ---
    x, y = P0
    power = [None, None, None, None, "5V", "GND", "GND", None]
    header(8, x, y, [arduino_net(p) if p else None for p in power], LCSC["H8"], "J10")
    analog = ["A0", "A1", "A2", "A3", "A4", "A5"]
    header(6, x + 22.86, y, [arduino_net(p) for p in analog], LCSC["H6"], "J11")
    # SCL e SDA do Leonardo são os mesmos D3 e D2: ficam sem ligação aqui
    # o GND desta barra fica sem ligação: o terra já chega pelos dois GND da barra de força (J10)
    hi = [None, None, None, None, "D13", "D12", "D11", "D10", "D9", "D8"]
    header(10, x - 9.144, y - 48.26, [arduino_net(p) if p else None for p in hi], LCSC["H10"], "J12")
    lo = ["D7", "D6", "D5", "D4", "D3", "D2", "D1", "D0"]
    header(8, x + 17.78, y - 48.26, [arduino_net(p) for p in lo], LCSC["H8"], "J13")

    # contorno do Arduino (só desenho) e furos de fixação dele
    fab_rect(x - 27.94, y - 50.8, x + 40.64, y + 2.54, pcbnew.F_Fab)
    # o furo de cima à esquerda do Arduino fica colado no pino SCL: fica de fora
    # o de baixo à direita ficaria colado na barra A0-A5 (que agora tem o corpo em cima): também fica de fora
    for (dx, dy) in ((-13.97, 0), (38.1, -33.02)):
        place("MountingHole", "MountingHole_3.2mm_M3", "", "", x + dx, y + dy)
    silk_text("ARDUINO LEONARDO POR BAIXO", 30.0, 88.0, 1.0, thick=0.16)

    # conector de expansão (não montado): 5V, GND e pinos livres
    exp = ["+5V", "GND", "EXP_D0", "EXP_D1", "EXP_D2", "EXP_D5", "EXP_D11", "EXP_D13"]
    header(8, 3.5, 51.0, exp, None, "J14", dnp=True, bottom=False)
    silk_text("5V GND RX TX D2 D5 D11 D13", 12.4, 53.6, 0.8, thick=0.13)
    silk_text("EXPANSAO", 12.4, 48.8, 0.9, thick=0.15)

    silk_text("BADRUMS", 26.0, 62.0, 2.6, thick=0.4)
    silk_text("7 pads + 2 pedais  v2", 26.0, 66.5, 1.1, thick=0.18)
    silk_text("J1-J7 pads (ponta + anel)", 26.0, 71.0, 0.9, thick=0.15)
    silk_text("J8 bumbo D7/D3  J9 chimbal D8/D9", 26.0, 73.5, 0.9, thick=0.15)


def main():
    build()
    board.Save(PCB)
    print("placa:", PCB)
    print("redes:", len(nets), "peças:", len(board.GetFootprints()))


main()
