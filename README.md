# baterna.ia

Bateria eletrônica feita em casa: piezos colados em pads e pedais de teclado ligados a um **Arduino Leonardo**,
que manda cada batida para um **painel no navegador**. O painel toca os sons (11 kits gravados), mostra a bateria
em 3D, calibra cada pad e ensina: tem um **curso** com 12 módulos e uma pista estilo "guitar hero" com as
**suas músicas** (você cola um link ou envia um arquivo, e ele separa a bateria e cria a pista sozinho).

![placa](hardware/imagens/placa_3d.png)

```
 piezo ──► circuito de proteção ──► Arduino Leonardo ──USB──► PC (painel no navegador) ──► som
 pedal ─────────────────────────────►    (firmware)             calibração · curso · músicas
```

---

## 1. Peças

### Eletrônica (montagem na protoboard)

| Peça | Qtd. | Observação |
|---|---|---|
| Arduino **Leonardo** (ou compatível com ATmega32U4) | 1 | precisa ser 32U4: o firmware usa USB MIDI |
| Disco piezo 27 a 35 mm com fios | 7 | caixa, tom 1, tom 2, surdo, chimbal, crash, ride |
| Resistor 1 MΩ | 7 | 1 por pad (descarrega o piezo) |
| Resistor 10 kΩ | 7 | 1 por pad, em série com a entrada |
| Diodo BAT85 ou 1N4148 | 14 | 2 por pad (protegem a entrada contra picos) |
| Protoboard 830 pontos + jumpers | 1 | |
| Fio de eletrônica (para estender os fios dos piezos) | alguns metros | |
| Cabo USB do Leonardo | 1 | |

### Pedais

| Peça | Qtd. | Observação |
|---|---|---|
| Pedal de sustain de teclado, plug P10, **normalmente aberto** | 1 ou 2 | bumbo e (opcional) pedal do chimbal |
| Adaptador P10 → P2 + borne de 4 parafusos | 1 por pedal | liga o pedal na protoboard |

### Pads

Qualquer superfície que vibre e não faça muito barulho: pad de estudo de borracha, pads de bateria eletrônica
usados, EVA grosso sobre madeira. O piezo vai colado embaixo do centro do pad, com fita dupla-face fina.

### Placa pronta (opcional, no lugar da protoboard)

A pasta [`hardware/`](hardware/README.md) tem uma placa de 100 × 100 mm que encaixa em cima do Leonardo, com
9 jacks P10 (7 pads e 2 pedais). Os arquivos para pedir já montada na JLCPCB estão em `hardware/fabricacao/`
(Gerber, BOM e posições). Veja as peças e as ligações em [hardware/README.md](hardware/README.md).

---

## 2. Montagem

O guia passo a passo da protoboard, com o furo de cada peça, está em [docs/montagem.md](docs/montagem.md).
Há também gabaritos para imprimir e conferir em [`docs/`](docs/) (abra os `.html` no navegador).

Um canal de piezo (repita para cada pad):

```
 piezo + (vermelho) ──┬── 1 MΩ ── GND ── piezo − (preto)
                      │
                      └── 10 kΩ ──┬──────────► entrada (A0 a A6)
                                  │
                       diodo A:   ├──▶|── 5V    (faixa do diodo no 5V)
                       diodo B:   └──|◀── GND   (faixa do diodo na entrada)
```

| Pad | Pino do Leonardo |
|---|---|
| Caixa | A0 |
| Tom 1 | A1 |
| Tom 2 | A2 |
| Surdo | A3 |
| Chimbal | A4 |
| Crash | A5 |
| Ride | A6 (= pino digital 4) |
| Bumbo (pedal) | pino 6 e pino 2 |
| Pedal do chimbal | pino 8 e pino 10 |

Dicas que pouparam tempo:
- Sempre ligue o GND do Arduino ao trilho − da protoboard. Sem isso, o canal "flutua" e dispara sozinho.
- O piezo solto na mesa dá várias batidas por pancada. Cole no pad e só então calibre.
- Pedal: os dois fios vão direto nos dois pinos (um deles fica em LOW e faz de terra). Se usar outros pinos,
  o botão **Detectar pedais** do painel acha quais são (o guia da protoboard usa o 7; a placa usa 7/3 e 8/9).

---

## 3. Instalar o software (Windows 10/11)

1. Baixe este repositório (botão **Code → Download ZIP**, ou `git clone`) numa pasta **fora** do OneDrive.
2. Abra o PowerShell nessa pasta e rode:

```powershell
powershell -ExecutionPolicy Bypass -File .\instalar.ps1 -Firmware
```

O instalador:
- instala o Python 3.12, o Git e o FFmpeg (pelo `winget`), se faltarem;
- cria o ambiente `.venv` e instala as bibliotecas (PyTorch para CPU, Demucs, yt-dlp e as outras);
- baixa os kits de bateria, os instrumentos da banda e os cenários 360° (uns 300 MB, todos de licença livre);
- com `-Firmware`, instala o `arduino-cli` e grava o firmware no Leonardo (ele pergunta a porta COM);
- cria o atalho **baterna.ia** na área de trabalho.

Opções: `-Porta COM5` (não pergunta a porta), `-Catalogo` (prepara as 15 músicas grátis do catálogo; demora uns
30 minutos), `-SemAtalho`.

Para gravar o firmware à mão: `arduino-cli upload -p COM5 --fqbn arduino:avr:leonardo firmware\detector`
(a biblioteca `MIDIUSB` precisa estar instalada). Feche o painel antes de gravar: os dois disputam a porta.

---

## 4. Usar

Abra pelo atalho **baterna.ia** (abre o painel numa janela própria) ou rode:

```powershell
.\.venv\Scripts\python.exe painel\server.py
```

e entre em http://localhost:8765. O servidor acha o Leonardo sozinho na porta USB.

1. **Aba Calibrar** (no painel do pad): bata em cada pad quando o painel pedir. Ele acerta a sensibilidade, o limiar
   e a proteção contra vazamento entre pads.
2. **Curso**: 12 módulos, do primeiro groove a viradas e independência, com metrônomo e pista.
3. **Músicas → Suas músicas**: cole o link de uma música (YouTube e outros sites aceitos pelo
   [yt-dlp](https://github.com/yt-dlp/yt-dlp)) ou envie um arquivo de áudio. O painel separa a bateria
   ([Demucs](https://github.com/adefossez/demucs)), acha o andamento e os compassos, tira as notas e cria quatro
   níveis: Básica, Média, Completa e Livre. Cada música leva uns 2 minutos num PC comum.

> **Direitos autorais:** as músicas que você baixar ou enviar ficam só no seu PC (pasta `painel/sounds/suas`,
> fora do git). Use só músicas que você tem direito de usar, e não publique as faixas geradas.

---

## O que tem em cada pasta

| Pasta | Conteúdo |
|---|---|
| `firmware/detector` | firmware principal: 7 piezos com limiar dinâmico, pedais, ajuste pela serial e USB MIDI |
| `firmware/diag`, `pedal_scan`, `pin_probe`, `blink/` | programas de teste e diagnóstico |
| `painel/` | servidor (`server.py`) e a interface (`index.html`, `kit3d.js`) |
| `tools/` | instaladores de sons e cenários, pipeline das suas músicas (`suas_musicas.py`), capturas |
| `hardware/` | placa em KiCad e arquivos para fabricar |
| `docs/` | guia de montagem, gabaritos, app do iPhone (`iphone.md`) |
| `ios/` | casca do app do iPhone (montada pelo GitHub Actions) |

## Créditos e licenças de terceiros

Nada disso vem junto no repositório: o instalador baixa direto da fonte.

| O quê | De onde | Licença |
|---|---|---|
| Kits de bateria | MuseScore General (S. Christian Collins, baseado no FluidR3) | MIT |
| Instrumentos da banda | FluidR3_GM (Frank Wen), via [midi-js-soundfonts](https://github.com/gleitz/midi-js-soundfonts) | CC BY 3.0 |
| Músicas do catálogo | Kevin MacLeod ([incompetech.com](https://incompetech.com)) | CC BY 4.0 |
| Cenários 360° e texturas | [Poly Haven](https://polyhaven.com) | CC0 |
| Separação da bateria | [Demucs](https://github.com/adefossez/demucs) (Meta) | MIT |
| Transcrição | [ADTOF](https://github.com/xavriley/ADTOF-pytorch) e [Beat This!](https://github.com/CPJKU/beat_this) | ver cada projeto |
| 3D | [three.js](https://threejs.org) | MIT |

## Licença

O código, o firmware e a placa deste projeto estão sob a licença MIT (veja [LICENSE](LICENSE)).
