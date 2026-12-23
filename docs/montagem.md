# baterna.ia: guia de montagem

> **Diário da primeira montagem.** A ordem dos pads mudou depois: a montagem atual (cabos P10 em bornes,
> todos os pads no mesmo padrão) está em [gabarito_protoboard_v2.html](gabarito_protoboard_v2.html).
> O circuito de cada canal e as lições daqui continuam valendo.

Estado em 2026-10-21. Versão visual: abra `docs/gabarito.html` no navegador.

## Convenções da protoboard (830 pontos, na horizontal)

- Os números das colunas **crescem para a direita**. Só os múltiplos de 5 estão impressos, e a marcação pode estar um pouco deslocada: **conte os furos**.
- "20A" = coluna 20, letra A. Os furos A a E da mesma coluna estão ligados entre si.
- A **letra A é a mais perto dos trilhos de cima**; a E é a mais longe.
- Trilho **+** = fileira de cima (junto da linha vermelha). Trilho **–** = fileira de baixo (a mais perto das letras).
- Os trilhos podem ser **cortados no meio**: use furos de trilho entre as colunas 31 e 33, perto do canal 2.
- Os furos dos trilhos **não têm a mesma numeração** das colunas de baixo. No fim da protoboard o trilho **acaba perto da coluna 55**. Para furos de trilho perto do fim, **conte a partir da ponta direita do trilho**: furo 1 = o último da direita, furo 2 = o anterior, e assim por diante (o último grupo de 5 furos vai do 1 ao 5).
- Cores de jumper em uso: azul = GND, branco = 5V, amarelo = A0.

## Circuito de um canal de piezo

| Nó | Ligações |
|---|---|
| S (sinal) | fio vermelho do piezo, 1 MΩ, 10 kΩ |
| GND | fio preto do piezo, outra ponta do 1 MΩ, diodo B (ponta sem faixa) |
| A0 (entrada) | outra ponta do 10 kΩ, diodo B (ponta com faixa), diodo A (ponta sem faixa), jumper ao Leonardo |
| 5V | diodo A (ponta com faixa) |

Diodos BAT85: a **faixa é o cátodo**.

## Canal 1: Caixa (A0), colunas 20, 23, 26 e 29 (área de dentro)

| # | Peça | Posição |
|---|---|---|
| 1 | fio vermelho do piezo 1 | 20A |
| 2 | resistor 1 MΩ, uma ponta | 20C |
| 3 | resistor 10 kΩ, uma ponta | 20E |
| 4 | fio preto do piezo 1 | 23A |
| 5 | 1 MΩ, outra ponta | 23B |
| 6 | diodo B, ponta sem faixa | 23C |
| 7 | jumper azul → GND do Leonardo | 23D |
| 8 | jumper amarelo → A0 do Leonardo | 26A |
| 9 | diodo B, ponta com faixa | 26B |
| 10 | diodo A, ponta sem faixa | 26C |
| 11 | 10 kΩ, outra ponta | 26E |
| 12 | diodo A, ponta com faixa | 29A |
| 13 | jumper branco → 5V do Leonardo | 29B |

## Alimentação dos trilhos (2 jumpers curtos, só na protoboard)

| # | Jumper | Pontas |
|---|---|---|
| 14 | GND para o trilho | 23E ↔ trilho **–**, entre as colunas 31 e 33 |
| 15 | 5V para o trilho | 29C ↔ trilho **+**, entre as colunas 31 e 33 |

Testes (continuidade, USB desconectado): trilho – ↔ 23D deve apitar; trilho + ↔ 29B deve apitar; trilho – ↔ trilho + **não** deve apitar (em Ω, escala 2000k, deve dar centenas de kΩ ou mais).

## Canal 2: Tom 1 (A1), colunas 35 e 38, usando os trilhos

| # | Peça | Posição |
|---|---|---|
| 16 | fio vermelho do piezo 2 | 35A |
| 17 | fio preto do piezo 2 | trilho – |
| 18 | resistor 1 MΩ, uma ponta | 35C |
| 19 | 1 MΩ, outra ponta | trilho – |
| 20 | resistor 10 kΩ, uma ponta | 35E |
| 21 | 10 kΩ, outra ponta | 38E |
| 22 | jumper → A1 do Leonardo | 38A |
| 23 | diodo B, ponta com faixa | 38B |
| 24 | diodo B, ponta sem faixa | trilho – |
| 25 | diodo A, ponta sem faixa | 38C |
| 26 | diodo A, ponta com faixa | trilho + |

## Canal Crash (A5), colunas 8 e 11: montado e testado em 2026-11-09

Mesmo padrão do Tom 1: vermelho 8A, preto no trilho – (em cima da coluna 6), 1 MΩ 8C ↔ trilho –, 10 kΩ 8E ↔ 11E, diodo B faixa 11B ↔ trilho –, diodo A sem faixa 11C ↔ faixa no trilho +, jumper 11A → A5.

O trilho da protoboard é **cortado no meio**: a metade esquerda não recebia GND nem 5V (parado, o Crash lia ~632 e disparava 30 vezes por segundo). Resolvido com 2 jumpers emendando as metades: trilho – (coluna 14) ↔ trilho – (coluna 33) e trilho + (coluna 14) ↔ trilho + (coluna 33). Depois disso: parado em 1, batidas de 43 a 991.

## Canal Chimbal (A4), colunas 53 e 56: montado e testado

Mesmo padrão do canal 2. Os furos de trilho são contados **a partir da ponta direita do trilho** (furo 1 = o último). Como o trilho do usuário ficou um pouco mais à direita do que no desenho, o que vale é a fileira certa (– ou +) e a perna alcançar o furo: todos os furos da mesma fileira são ligados entre si.

Teste em 2026-10-22 (piezo solto): parado, nível entre 5 e 9 e nenhum disparo fantasma (o trilho – está ligado ao GND); batendo só nele, picos de 44 a 516, sem disparar Caixa nem Tom 1. Duas batidas geraram um evento fraco e, 20 a 30 ms depois, um forte (piezo solto quicando); reavaliar depois de colar o piezo no pad.

| # | Peça | Posição |
|---|---|---|
| 1 | fio preto do piezo | trilho –, furo 5 |
| 2 | fio vermelho do piezo | 53A |
| 3 | resistor 1 MΩ, uma ponta | 53C |
| 4 | 1 MΩ, outra ponta | trilho –, furo 3 |
| 5 | resistor 10 kΩ, uma ponta | 53E |
| 6 | 10 kΩ, outra ponta | 56E |
| 7 | jumper → A4 do Leonardo | 56A |
| 8 | diodo B, ponta com faixa | 56B |
| 9 | diodo B, ponta sem faixa | trilho –, furo 1 |
| 10 | diodo A, ponta sem faixa | 56C |
| 11 | diodo A, ponta com faixa | trilho +, furo 2 |

Antes de ligar o USB (continuidade): último grupo de furos do trilho – ↔ 23D deve apitar, e o último grupo do trilho + ↔ 29B também. Se não apitar, o trilho está cortado no meio: mover o jumper (14 ou 15) para um furo de trilho mais perto.

## Canal Tom 2 (A2), colunas 41 e 44: montado e testado

Gabarito visual: `docs/gabarito_tom2.svg`. Furos de trilho contados da ponta direita. No primeiro teste o sinal saiu fraquinho (picos de 5 a 11): um diodo estava invertido. Conferir sempre que as **duas faixas** fiquem "para cima" no desenho (diodo A com a faixa no trilho +, diodo B com a faixa em 44B).

| # | Peça | Posição |
|---|---|---|
| 1 | fio vermelho do piezo (com fita vermelha) | 41A |
| 2 | fio preto do piezo (sem fita) | trilho –, furo 9 |
| 3 | resistor 1 MΩ, uma ponta | 41C |
| 4 | 1 MΩ, outra ponta | trilho –, furo 15 |
| 5 | resistor 10 kΩ, uma ponta | 41E |
| 6 | 10 kΩ, outra ponta | 44E |
| 7 | jumper → A2 do Leonardo | 44A |
| 8 | diodo B, ponta com faixa | 44B |
| 9 | diodo B, ponta sem faixa | trilho –, furo 12 |
| 10 | diodo A, ponta sem faixa | 44C |
| 11 | diodo A, ponta com faixa | trilho +, furo 13 |

## Extensão dos fios dos piezos

Os fios do piezo são curtos e finos demais para o conector de alavanca. O que funcionou: emendar cada fio do piezo num pedaço de fio de eletrônica (enrolar o cobre fino em volta do cobre do fio grosso, 5 voltas, e cobrir com fita isolante), uma emenda separada da outra (uma uns 3 cm à frente da outra). Marcar com fita vermelha o fio do sinal. Testes com o multímetro em continuidade: da solda do piezo até a ponta do fio comprido tem que apitar; entre os dois fios compridos não pode apitar.

## Interferência (crosstalk) medida em 2026-10-26

Batendo só no Chimbal, o Tom 1 e a Caixa recebem o mesmo tanto ou mais que o próprio Chimbal (ex.: Chimbal 609, Tom 1 607, Caixa 604); batendo no Tom 1, o Chimbal quase não sente. Um vazamento maior que a batida não se resolve por software. Teste pendente: segurar o piezo do Chimbal no ar e dar petelecos; se Caixa e Tom 1 ainda dispararem, é elétrico (fio ou GND); se pararem, é mecânico (mesa ou pad). Regra provisória no painel: Chimbal → Tom 1 em 200%.

## Canais futuros (mesmo padrão, 2 colunas cada)

| Canal | Pad | Entrada | Coluna S | Coluna A0 |
|---|---|---|---|---|
| 4 | Surdo | A3 | 47 | 50 |
| 7 | Ride | A6 (pino 4) | 14 | 17 |

(As colunas 2 a 17 estão livres, à esquerda do canal 1. Os furos de trilho desses canais precisam ser definidos por contagem pela ponta do trilho, porque a numeração do trilho é diferente da de baixo.)

## Mapa de distâncias (coluna do fio vermelho de cada canal)

| De | Para | Colunas | Salto |
|---|---|---|---|
| Crash (futuro) | Ride (futuro) | 8 → 14 | 6 furos |
| Ride (futuro) | Caixa | 14 → 20 | 6 furos |
| Caixa | Tom 1 | 20 → 35 | 15 furos |
| Tom 1 | Tom 2 (futuro) | 35 → 41 | 6 furos |
| Tom 2 (futuro) | Surdo (futuro) | 41 → 47 | 6 furos |
| Surdo (futuro) | Chimbal | 47 → 53 | 6 furos |

A Caixa usa 4 colunas (20, 23, 26 e 29); os jumpers dos trilhos (GND e 5V) ficam na coluna 32.

## Pedal do bumbo (pino 7 e pino 2)

- Pedal de sustain, plug mono (1 anel preto), **normalmente aberto**.
- Pedal → adaptador P10→P2 → conector verde de 4 parafusos. Os furos 1, 2 e 3 ficam ligados entre si (corpo do plug) e o furo 4 é a ponta; pisar liga o furo 4 aos outros três.
- Ligação final: **furo 1 → pino 7** e **furo 4 → pino 2** do Leonardo. Os furos 2 e 3 ficam soltos.
- O firmware mantém o pino 2 em LOW (faz de GND) e lê o pino 7 com pull-up. Um GND comum não funcionou no primeiro teste.

## Mapa de pinos do Leonardo

| Pad | Entrada |
|---|---|
| Caixa | A0 |
| Tom 1 | A1 |
| Tom 2 | A2 |
| Surdo | A3 |
| Chimbal | A4 |
| Crash | A5 |
| Ride | A6 (= pino digital 4) |
| Bumbo (pedal) | pino 7 (entrada) e pino 2 (referência em LOW) |
| Pedal do chimbal | pino 8 (entrada) e pino 9 (referência em LOW); conector verde furo 1 → 8, furo 4 → 9 |

Evite os pinos 0 e 1 (serial) e o 6 (A7, reservado).

## Lições aprendidas

- Sem o jumper do GND até o trilho –, o canal 2 fica "flutuando" e dispara sozinho (nível alto parado). Sempre testar a continuidade trilho – ↔ GND.
- O piezo solto "pula" na mesa e dá várias batidas por pancada. Colado no pad, o sinal muda; recalibrar depois.
- Pedal: dois pinos de entrada ligados entre si, sem GND no meio, não mudam nada quando se pisa.

## Testes úteis

- `firmware/pedal_scan`: descobre quais terminais do conector o pedal liga entre si (4 pinos: 2, 3, 5 e 7).
- `firmware/pin_probe`: mostra quais pinos digitais (2 a 13) estão ligados ao GND.
- `tools/capture.py` com `firmware/diag`: grava a forma de onda de uma batida.

## Como rodar o painel

```powershell
.\.venv\Scripts\python.exe painel\server.py
```

Abre em http://127.0.0.1:8765 e usa a COM do Leonardo (feche o monitor serial antes). Para gravar o firmware:

```powershell
arduino-cli upload -p COM5 --fqbn arduino:avr:leonardo firmware\detector
```

(Pare o painel antes de gravar, porque ele segura a porta.)
