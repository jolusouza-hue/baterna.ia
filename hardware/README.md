# Placa do Badrums (v2)

Placa de 100 × 100 mm que encaixa por cima do Arduino Leonardo, com 9 jacks P10 na borda: 7 pads e 2 pedais.
Tem o mesmo circuito da protoboard em cada entrada: 1 MΩ para o terra, 10 kΩ em série e dois diodos 1N4148W.
O firmware atual funciona com ela (falta só um ajuste pequeno de pinos quando a placa chegar).

![placa](imagens/placa_3d.png)

As 4 barras de pinos do Arduino ficam com o **corpo em cima** e os **pinos longos para baixo**, atravessando a placa,
como num shield de Arduino comprado pronto. Assim a fábrica solda tudo numa montagem só do lado de cima.
(A imagem 3D do KiCad mostra os pinos para cima: é só o desenho padrão da peça.)

## Arquivos para a JLCPCB (pasta `fabricacao/`)

| Arquivo | Onde usar no site |
|---|---|
| `GERBER_badrums.zip` | "Add gerber file" (o desenho da placa) |
| `BOM_badrums.csv` | na montagem (PCB Assembly), campo "BOM" |
| `CPL_badrums.csv` | na montagem, campo "CPL" (posições) |

## Como pedir (cotação de 18/11/2026, pelo app JLCONE, que sai mais barato que o site)

1. Suba o `GERBER_badrums.zip`. Escolha **HASL (com chumbo)** — o OSP não aceita a montagem Econômica.
2. Ligue **Montagem de PCB**: **Econômico**, **Lado Superior**, **2** placas montadas (das 5).
   Ligue "Confirmar Colocação de Peças" (a fábrica manda foto para aprovar antes de soldar).
3. Suba a BOM e a CPL. Se for soldar os jacks por conta própria, desmarque a linha **PJ-623A3-G** e confirme "Não colocar".
4. Na observação da montagem (Assembly Remark), em inglês:
   *Pin headers J10, J11, J12, J13 (Arduino shield): plastic body on TOP side, LONG pins pointing DOWN through the board, soldered on bottom. Same as a standard Arduino shield.*
5. Descrição do produto: Research/Education/DIY → DIY Hobby Circuit Board.
6. Frete: **Global Standard Direct Line** (o imposto já vem pago, cerca de 100% sobre produtos + frete).

| Versão | Total com imposto e cupom de US$ 10 |
|---|---|
| Barras soldadas, sem jacks | **US$ 49,92** (visto na tela de pagamento) |
| Barras e jacks soldados (tudo pronto) | ~US$ 79 (estimado) |

Os cupons da Black Friday não valem: os de PCB/PCBA pedem pedido acima de US$ 50 ou US$ 100 sem frete.

## Decisão pendente: qual jack usar

O jack da placa (XKB PJ-623A3-G) só se compra na China e a JLC não vende avulso. Opções avaliadas:

- **Fábrica solda o PJ-623** (versão tudo pronto, ~US$ 79): certeza total.
- **Jacks Rontek (já comprados) na caixa Patola, ligados por fio** nos furos da placa: certeza total, sem gasto.
- **Trocar os furos pelo jack da PIX** (Mercado Livre, kit de 10 por R$ 28,90, 3 terminais, formato Neutrik):
  precisa redesenhar a placa; medidas a conferir com um gabarito impresso quando o kit chegar.
- **Trocar os furos por bornes de parafuso** (3 vias por entrada): aceita qualquer jack de qualquer marca, preso na caixa
  e ligado por fio. Ideia preferida para ter flexibilidade; ainda não feita.

Descartados: PJ-612A e MXT 80.1.045 (ficam em pé, terminais por trás), Neutrik original (R$ 25 cada, sai mais caro que a fábrica soldar).

## Peças

| Código LCSC | Peça | Qtd. |
|---|---|---|
| C2884927 | Jack P10 estéreo deitado, com rosca (XKB PJ-623A3-G) | 9 |
| C22935 | Resistor 1 MΩ 0603 | 10 |
| C25804 | Resistor 10 kΩ 0603 | 12 |
| C21189 | Resistor 0 Ω 0603 (escolhe a ponta do jack) | 4 |
| C81598 | Diodo 1N4148W (SOD-123) | 20 |
| C492407 | Barra de 8 pinos | 2 |
| C492405 | Barra de 6 pinos | 1 |
| C492409 | Barra de 10 pinos | 1 |

## Ligações

| Jack | Ponta (pino 2) | Anel (pino 3) |
|---|---|---|
| J1 Caixa | A0 | A7 (D6), segunda zona |
| J2 Tom 1 | A1 | não usado |
| J3 Tom 2 | A2 | não usado |
| J4 Surdo | A3 | não usado |
| J5 Chimbal | A4 | não usado |
| J6 Crash | A5 | A10 (D10), segunda zona |
| J7 Ride | A6 (D4) | A11 (D12), segunda zona |
| J8 Bumbo | D7 | D3 |
| J9 Pedal do chimbal | D8, com 10 kΩ para o 5 V | D9, com 10 kΩ para o 5 V |

O corpo de todos os jacks (pino 1) é o terra. O terra chega ao Arduino pelos 2 GND da barra de força (J10);
o GND da barra J12 fica sem ligação.
O pedal do chimbal aceita pedal liga/desliga ou pedal de expressão (contínuo).
As segundas zonas e o pedal contínuo precisam de uma atualização do firmware para funcionar.

**Conector de expansão (J14, não montado):** 5V, GND, RX, TX, D2, D5, D11 e D13, para LEDs ou uma tela no futuro.
**Furos de fixação:** 2 (os outros 2 furos do Arduino ficariam colados nas barras).

## Ponto de atenção: ponta ou anel do jack

A folha de dados do PJ-623 não diz com clareza qual dos dois pinos de trás é a ponta e qual é o anel.
A placa considera **pino 2 = ponta**.

- **Caixa, Crash e Ride:** os dois pinos têm circuito. Se estiver ao contrário, só o firmware muda.
- **Tom 1, Tom 2, Surdo e Chimbal:** cada um tem dois resistores de 0 Ω. O R da ponta "A" vem montado e o "B" fica vazio.
  Se o pad não responder, é só passar o resistor de 0 Ω para o lugar vazio do lado.
- **Pedais:** os dois pinos vão para o Arduino, e o firmware descobre qual é qual.

## Como gerar de novo

Com o Python do KiCad 10 (`%LOCALAPPDATA%\Programs\KiCad\10.0\bin\python.exe`), na pasta do projeto:

```
python hardware/gen/make_board.py                    # peças e ligações
python hardware/gen/route.py --first HH_T,HH_R       # trilhas e planos de terra (rode sempre depois do make_board)
kicad-cli pcb drc hardware/badrums.kicad_pcb
kicad-cli pcb export gerbers --output hardware/fabricacao/gerber --layers F.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts hardware/badrums.kicad_pcb
kicad-cli pcb export drill --output hardware/fabricacao/gerber/ --excellon-separate-th hardware/badrums.kicad_pcb
python hardware/gen/jlc_files.py                     # BOM, CPL e o zip (--sem-barras: lista sem as barras)
```

Os desenhos do jack vieram da biblioteca da LCSC (pasta `lib/`).
