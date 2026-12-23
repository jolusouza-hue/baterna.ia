# baterna.ia

Bateria eletrônica feita em casa: piezos colados em pads e pedais de teclado ligados a um **Arduino Leonardo**,
que manda cada batida para um **painel no navegador**. O painel toca os sons (11 kits gravados), mostra a bateria
em 3D, calibra cada pad e ensina: tem um **curso** com 12 módulos e uma pista estilo "guitar hero" com as
**suas músicas** (você cola um link ou envia um arquivo, e ele separa a bateria e cria a pista sozinho).

![protoboard](docs/imagens/protoboard.png)

*A montagem de referência: 7 pads na protoboard, cada um chegando por um cabo P10 num borne de parafuso.*

```
 pad (piezo) ──cabo P10──► borne ──► proteção ──► Arduino Leonardo ──USB──► PC (painel) ──► som
 pedal ──────cabo P10──► borne ──────────────────►   (firmware)       calibração · curso · músicas
```

---

## 1. Peças

### Eletrônica (protoboard)

| Peça | Qtd. | Observação |
|---|---|---|
| Arduino **Leonardo** (ou compatível com ATmega32U4) | 1 | precisa ser 32U4: o firmware usa USB MIDI |
| Protoboard 830 pontos | 1 | |
| Kit de jumpers rígidos 22 AWG (2 a 125 mm) | 1 | o gabarito diz o tamanho de cada jumper |
| Resistor 1 MΩ | 7 | 1 por pad (descarrega o piezo) |
| Resistor 10 kΩ | 7 | 1 por pad, em série com a entrada |
| Diodo BAT85 ou 1N4148 | 14 | 2 por pad (protegem a entrada contra picos) |
| Borne de parafuso 2 vias (KF301) | 9 | 1 por pad e 1 por pedal: o cabo P10 entra aqui |
| Cabo USB do Leonardo | 1 | |

### Pads e cabos

| Peça | Qtd. | Observação |
|---|---|---|
| Disco piezo 27 a 35 mm | 7 | caixa, tom 1, tom 2, surdo, chimbal, crash, ride |
| Jack P10 fêmea (mono) | 7 | fica no pad, soldado no piezo (vermelho na ponta, preto no terra) |
| Cabo P10 | 7 | uma ponta vai no pad; na outra, corte o plug e prenda os fios no borne |
| Pad | 7 | pad de estudo de borracha, pad de bateria eletrônica usado, EVA grosso sobre madeira |

O piezo vai colado embaixo do centro do pad, com fita dupla-face fina.

### Pedais

| Peça | Qtd. | Observação |
|---|---|---|
| Pedal de sustain de teclado, plug P10 | 1 ou 2 | bumbo e (opcional) pedal do chimbal; aberto ou fechado, o painel inverte |
| Cabo/adaptador P10 com uma ponta cortada | 1 por pedal | os dois fios vão num borne |

### Placa própria (projeto, ainda não fabricado)

A pasta [`hardware/`](hardware/README.md) tem o projeto de uma placa de 100 × 100 mm que encaixa em cima do
Leonardo, com 9 jacks P10 (7 pads e 2 pedais), e os arquivos para a JLCPCB em `hardware/fabricacao/`.
**Ela ainda não foi fabricada nem testada**: a montagem que funciona hoje é a da protoboard. Use por sua conta.

---

## 2. Montagem

O gabarito da protoboard, furo por furo e pad por pad, está em
[`docs/gabarito_protoboard_v2.html`](docs/gabarito_protoboard_v2.html): baixe e abra no navegador (dá para imprimir
e marcar cada peça). Todos os pads seguem o mesmo padrão; a imagem do topo é a visão geral dele.
O [`docs/montagem.md`](docs/montagem.md) explica o circuito, os pedais e o que deu errado no caminho.

Um canal (repita para cada pad):

```
 borne: fio vermelho (ponta) ──┬── 1 MΩ ── GND ── borne: fio preto (terra)
                               │
                               └── 10 kΩ ──┬──────────► entrada do Arduino
                                           │
                                diodo A:   ├──▶|── 5V    (faixa do diodo no 5V)
                                diodo B:   └──|◀── GND   (faixa do diodo na entrada)
```

Onde cada pad entra, na ordem da protoboard (da esquerda para a direita):

| Pad | Crash | Chimbal | Caixa | Tom 1 | Surdo | Tom 2 | Ride |
|---|---|---|---|---|---|---|---|
| Entrada | A0 | A2 | A3 | A5 | A8 (pino 8) | A9 (pino 9) | A7 (pino 6) |

Ligou em outra entrada? Não precisa refazer: no painel, **Kit inteiro → O que cada P10 toca** escolhe qual som
cada entrada toca. Os pedais vão em dois pinos digitais quaisquer (um deles fica em LOW e faz de terra), e o botão
**Detectar pedais** acha quais são.

Dicas que pouparam tempo:
- Ligue o GND do Arduino nas duas metades do trilho − (o trilho é cortado no meio). Sem terra, o canal "flutua"
  e dispara sozinho.
- O piezo solto na mesa dá várias batidas por pancada. Cole no pad e só então calibre.
- Pad com ruído parado? Primeiro troque o cabo P10 (malha partida é comum) e depois o furo da protoboard
  (furo gasto também faz ruído).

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
