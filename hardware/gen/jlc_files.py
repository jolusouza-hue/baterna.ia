"""Gera a lista de peças (BOM) e as posições (CPL) no formato da JLCPCB, e o .zip dos Gerbers.

Rodar com o Python do KiCad depois de exportar os Gerbers para hardware/fabricacao/gerber.
"""
import csv
import sys
import os
import zipfile
from collections import OrderedDict

import pcbnew

HW = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HW, "fabricacao")
TOM = pcbnew.ToMM
# As barras de pinos agora ficam com o corpo em cima da placa, então a fábrica solda tudo na montagem de um lado só.
# --sem-barras: gera a lista sem elas (para quem quer comprar e soldar as barras por conta própria).
SKIP_HEADERS = "--sem-barras" in sys.argv
SUFIXO = "_sem_barras" if SKIP_HEADERS else ""

board = pcbnew.LoadBoard(os.path.join(HW, "badrums.kicad_pcb"))

groups = OrderedDict()
rows = []
for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    if not ref or fp.IsDNP() or fp.IsExcludedFromBOM() or not fp.HasField("LCSC"):
        continue
    if SKIP_HEADERS and fp.GetFPID().GetLibItemName().wx_str().startswith("PinHeader"):
        continue
    lcsc = fp.GetFieldText("LCSC")
    key = (fp.GetValue(), fp.GetFPID().GetLibItemName().wx_str(), lcsc)
    groups.setdefault(key, []).append(ref)
    # centro da peça: para as barras de pinos (origem no pino 1) usa o centro dos pads
    if fp.GetFPID().GetLibItemName().wx_str().startswith("PinHeader"):
        box = None
        for p in fp.Pads():
            b = p.GetBoundingBox()
            if box is None:
                box = b
            else:
                box.Merge(b)
        c = box.GetCenter()
    else:
        c = fp.GetPosition()
    rot = fp.GetOrientationDegrees()
    if fp.GetFPID().GetLibItemName().wx_str().startswith("PinHeader"):
        rot += 90        # o modelo da JLCPCB para barra de pinos é deitado 90° em relação ao do KiCad
    rows.append([ref, f"{TOM(c.x):.4f}mm", f"{-TOM(c.y):.4f}mm",
                 "Bottom" if fp.IsFlipped() else "Top", f"{rot % 360:.1f}"])

with open(os.path.join(OUT, f"BOM_badrums{SUFIXO}.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for (value, footprint, lcsc), refs in groups.items():
        w.writerow([value, ",".join(refs), footprint, lcsc])

with open(os.path.join(OUT, f"CPL_badrums{SUFIXO}.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    w.writerows(rows)

gerber_dir = os.path.join(OUT, "gerber")
with zipfile.ZipFile(os.path.join(OUT, "GERBER_badrums.zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for name in sorted(os.listdir(gerber_dir)):
        if not name.endswith(".gbrjob"):
            z.write(os.path.join(gerber_dir, name), name)

print("peças diferentes:", len(groups), " peças montadas:", len(rows))
for (value, footprint, lcsc), refs in groups.items():
    print(f"  {lcsc:9s} {value:11s} x{len(refs):<3d} {footprint}")
