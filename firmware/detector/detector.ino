// Detector de batidas multicanal (até 7 piezos nas entradas analógicas).
// Por canal: máquina de estados IDLE -> PEAK (captura o pico) -> MASK (ignora) -> IDLE.
// env acompanha o maior sinal visto durante PEAK e MASK (a batida e o tremor do piezo)
// e depois decai em curva (exponencial, constante de tempo 2^decay ms: 5 = 32 ms, 7 = 128 ms), igual em pad
// de sinal grande ou pequeno. Em IDLE uma batida nova só vale se passar de threshold + 1,5 * env:
// o tremor tardio e fraco fica abaixo, mas uma batida bem mais forte (rulo) passa.
// (Antes o env descia em reta, -1 por ms: num pad de sinal pequeno, como o chimbal, sumia em ~70 ms
// e não segurava o toque duplo que vem ~100 ms depois.)
// Canais desativados não são lidos (pino solto geraria batida fantasma).
//
// Saída serial:
//   PAD:<pad>:<velocity 1..127>:<pico>      uma linha por batida
//   L:<pad>:<nivel>                         maior nível dos últimos 25 ms (só com live=1)
//   CFG <pad> en=.. thr=.. peak=.. mask=.. decay=.. max=.. base=..
// Entrada serial (uma linha por comando):
//   SET <pad> <nome> <valor>   nomes: en thr peak mask decay max pin (pin = qual entrada A0-A6 a peça lê)
//   SET live <0|1>
//   SET xtalk <0..100>   rejeição de crosstalk em % (0 = desligada)
//   SET xhold <0..20>    espera (ms) antes de decidir a rejeição; saída XDROP:<pad>:<amp>:<outra> quando descarta
//   SET xwin <ms>        janela de tempo da rejeição
//   SET gain <0|1>       1 = referência interna de 2,56 V: o mesmo sinal vale o dobro (saída GAIN:<0|1>)
//   SET fast <0|1>       1 = leitura rápida: uma leitura por canal e ADC a 1 MHz (saída SCAN:<µs por volta>)
//   SET rise <n>         nível (acima do repouso) que marca o começo da vibração de um canal
//   SET late <us>        quem começou a vibrar <us> depois de outro pad ativo é vazamento (0 = desligado)
//   SET latek <pct>      ...a não ser que seja mais forte que <pct> % do outro
//   Com learn=1, cada batida também manda XT:<pad>:<d0>,<d1>,... = µs entre o começo da vibração de
//   cada canal e o deste (positivo = começou depois; x = não vibrou)
//   SET hpf <Hz>         filtro: tira a vibração lenta (estrutura, pisada) e deixa o estalo da batida (0 = desligado)
//   SET auto <x10>       limiar automático: pelo menos <x10>/10 vezes o chiado medido em repouso (0 = desligado)
//                        com live=1 manda N:<pad>:<chiado> a cada 0,5 s
//   SET tail <0|1>       medir tremor: depois de cada batida manda TL:<pad>:<força>:<m5>,<m10>,<m20>,<m40>,<m80>
//                        (maior sinal até 5, 10, 20, 40 e 80 ms depois da batida)
//   SET midi <0|1>       também toca como instrumento MIDI USB (canal 10, notas General MIDI)
//   SET hhinv <0|1>, SET hhopen <0|1>   só para o MIDI: pedal do chimbal invertido / chimbal sempre aberto
//   SET forget 1         apaga os ajustes guardados (no próximo boot volta ao padrão)
//   Os mesmos comandos também valem por MIDI SysEx: F0 7D <texto> F7 (é assim que o celular ajusta)
//   GET
//
// Os ajustes (pinos, limiares, pedais, crosstalk...) ficam guardados na EEPROM do Arduino: 1,5 s
// depois do último SET ele grava sozinho, aos poucos (um byte por volta, sem parar a leitura).
// Assim ele funciona igual ligado em outro aparelho (celular) sem o painel do PC mandar nada.
// live, scan, learn, tail e midi não ficam guardados (o MIDI sempre liga no boot).

#include <MIDIUSB.h>
#include <avr/eeprom.h>

const uint8_t NCH = 7;
// Pinos como estão ligados nesta protoboard: a Caixa chega no A0 e o Tom 1 no A3
// (o pino A1 deste Leonardo tem mau contato e fica com o Surdo, desligado).
// Entradas analógicas que dá para escolher (A0..A6). O painel diz qual entrada é de cada peça com
// "SET <peça> pin <0-6>"; sem esse comando vale a ligação abaixo.
// A6..A11 do Leonardo ficam na barra digital: A6 = pino 4, A7 = 6, A8 = 8, A9 = 9, A10 = 10, A11 = 12
const uint8_t AN[12] = {A0, A1, A2, A3, A4, A5, A6, A7, A8, A9, A10, A11};
// Ordem na protoboard (gabarito v2): Crash A0, Chimbal A2, Caixa A3, Tom 1 A5, Surdo A8 (pino 8), Tom 2 A9 (pino 9), Ride A7 (pino 6)
uint8_t PINS[NCH] = {A3, A5, A9, A8, A2, A0, A7};

// Pedal do bumbo (chave normalmente aberta entre o pino 7 e o GND). Aparece como pad 7.
// Comandos: SET 7 en|vel|mask|inv|rel <valor>. Saída: PAD:7:<vel>:0 quando o pedal é pisado.
uint8_t PEDAL_PIN = 6;   // o painel pode trocar: SET pedalpins <pino> <ref> (Detectar pedais)          // nesta montagem o fio do pedal do bumbo está no pino 6
uint8_t PEDAL_REF_PIN = 2;   // fica em LOW o tempo todo e faz o papel de GND do pedal
struct Pedal {
  bool enabled;
  bool inverted;       // inverte a lógica (pedal normalmente fechado)
  uint8_t vel;         // velocity fixa de cada batida
  uint16_t maskMs;     // tempo mínimo entre duas batidas (filtra o tremor do contato)
  uint8_t relMs;       // o pedal precisa ficar solto esse tempo antes de uma pisada nova valer:
                       // o tremor do contato quando o batedor volta não vira batida
  bool down;
  uint32_t lastMs;
  uint32_t upMs;       // quando o pedal soltou pela última vez
};
Pedal pedal = {true, false, 100, 40, 20, false, 0, 0};

// Pedal do chimbal (chave entre o pino 8 e o pino 10, que fica em LOW; nesta montagem o fio está no 10).
// Saída: HH:1 quando pisa (chimbal fechado), HH:0 quando solta (aberto). Filtro de 8 ms contra tremor.
uint8_t HH_PIN = 8;   // o painel pode trocar: SET hhpins <pino> <ref>
uint8_t HH_REF_PIN = 10;
uint8_t hhState = 2, hhRaw = 2;
uint32_t hhChangeMs = 0;

enum State : uint8_t { IDLE, PEAK, HOLD, MASK };

struct Channel {
  bool enabled;
  uint8_t decayShift;           // envq -= envq >> decayShift a cada ms (curva com constante 2^decay ms)
  uint16_t threshold;           // acima do repouso
  uint16_t peakWindowUs;        // janela de captura do pico
  uint16_t maskMs;              // mínimo entre batidas
  uint16_t maxAmp;              // amplitude que vale velocity 127
  State state;
  int32_t base16;               // repouso * 16
  uint32_t envq;                // env * 256 (o limiar que sobe depois da batida, com fração para decair em curva)
  uint16_t peak, liveMax;
  uint32_t tStartUs, tMaskMs;
  uint16_t lastAmp;             // amplitude da última batida enviada (para a rejeição de crosstalk)
  uint32_t lastEmitMs;          // quando ela foi enviada
  uint16_t pending;             // amplitude da batida que espera a decisão (estado HOLD)
  uint32_t lastStartUs;         // início (onset) da última batida enviada
  int32_t lp16;                 // parte lenta do sinal * 16 (filtro, SET hpf)
  uint32_t lpUs;                // quando o filtro foi atualizado
  uint16_t noise, nwin;         // chiado medido em repouso (SET auto) e o maior da janela atual
  uint32_t idleMs;              // quando o canal voltou a esperar batida
};

Channel ch[NCH];
bool live = false;
bool gain2 = false;            // referência interna de 2,56 V em vez dos 5 V
bool fastRead = false;         // uma leitura por canal e ADC mais rápido: mais amostras em cada batida

// Rejeição de crosstalk (como o "crosstalk cancel" dos módulos Roland): cada batida enviada deixa
// um envelope de proteção que começa na força dela e cai em linha reta até zero em xwinMs. Uma
// batida em outro canal é descartada se vale menos que xtalk % (ou xm) desse envelope. Um fantasma
// nunca começa antes da batida que o causou, então só vale como fonte quem começou antes (ou junto).
uint8_t xtalk = 35;             // 0 = desligado
uint8_t xwinMs = 40;
const int32_t ONSET_SLACK_US = 1000;
// Sensor de referência (opcional): um piezo preso na mesa ou estante, sem som. Ele sente a
// vibração da estrutura; uma batida num pad que não é bem mais forte que ele é vibração, não batida.
int8_t refCh = -1;
// Espera antes de decidir: cada batida aguarda xholdMs depois da janela de pico, para que um
// vizinho mais forte que começou um pouco depois ainda seja visto e vença (0 = decide na hora).
uint8_t xholdMs = 3;
// Matriz aprendida: xm[de][para] = % que a batida de "para" precisa ter, em relação à de "de",
// para não ser tratada como fantasma. 0 = usa o valor global xtalk.
uint8_t xm[NCH][NCH];
// Modo aprender: junta o maior sinal de cada canal em torno de cada batida e manda XL:<pad>:<a0>,...
bool learn = false;
uint16_t lmax[NCH];
uint32_t lmaxMs[NCH];
// Bumbo como fonte de interferência: a pisada balança a mesa e os piezos pegam. Por canal,
// kickAmp[i] = força abaixo da qual uma batida em i, até kickWinMs depois da pisada, é fantasma.
uint16_t kickAmp[NCH];
uint8_t kickWinMs = 30;
uint32_t kickMs = 0;
bool kickSeen = false;
bool kickReport = false;        // modo aprender: junta o maior sinal de cada canal depois da pisada
uint16_t kmax[NCH];
uint32_t lastMs, lastLiveMs;
// Começo da vibração: o pad batido treme primeiro e o vazamento chega depois pela estrutura.
// riseUs marca quando o canal passou de riseLvl; volta a zero depois de 15 ms em silêncio.
uint8_t riseLvl = 8;
uint16_t lateUs = 0;
uint16_t lateK = 300;
bool risen[NCH];
uint32_t riseUs[NCH], quietMs[NCH];
// Última vez que o canal ficou abaixo do limiar. Uma batida de piezo some em dezenas de ms;
// se o sinal passa STUCK_MS inteiro acima do limiar, o repouso mudou (fio mexido, troca de
// referência) e o canal mede o repouso de novo em vez de disparar sem parar.
uint32_t lowMs[NCH];
const uint16_t STUCK_MS = 400;
// Teste de ligação dos pedais (SET scan 1), ver scanPins()
bool pinScan = false;
// Filtro do sinal (SET hpf): a estrutura balançando (pisada, estante) chega como uma onda lenta,
// e a batida como um estalo rápido. O filtro acompanha a parte lenta e mede a batida acima dela.
// Durante a batida ele fica parado, para não comer a força medida.
uint16_t hpfHz = 0;
uint32_t hpfTauUs = 0;
// Limiar automático (SET auto): em repouso cada canal mede o próprio chiado (maior valor em 0,5 s,
// fora das batidas) e o limiar efetivo nunca fica abaixo de autoMul/10 vezes esse chiado.
uint8_t autoMul = 0;
uint32_t noiseWinMs = 0;
// Medir tremor (SET tail 1): o quanto cada pad continua vibrando depois da batida.
bool tailOn = false;
const uint8_t TAIL_N = 7;   // tremor medido até 160 ms (toque duplo aparece por volta de 100 ms)
const uint8_t TAIL_EDGES[TAIL_N] = {5, 10, 20, 40, 80, 120, 160};
uint16_t tailMax[NCH][TAIL_N];
uint16_t tailAmp[NCH];
uint32_t tailMs[NCH];
bool tailBusy[NCH];
// MIDI USB: o Leonardo também aparece no computador como instrumento MIDI (canal 10, General MIDI).
bool midiOn = true;
bool hhInv = false, hhOpenAlways = false, hhUsed = false;
const uint8_t NOTES[8] = {38, 48, 45, 43, 42, 49, 51, 36};   // caixa, tons, surdo, chimbal, crash, ride, bumbo
char lastPairs[64] = "x";
void pedalPins();

char cmd[40];
uint8_t cmdLen = 0;

// ---- Ajustes guardados na EEPROM ----
const uint16_t SAVE_MAGIC = 0xBD02;   // muda se o formato abaixo mudar (aí o que estava gravado é ignorado)
struct SavedCh { uint8_t en, decay; uint16_t thr, peak, mask, max; };
struct Saved {
  uint16_t magic;
  uint8_t pins[NCH];
  SavedCh c[NCH];
  uint8_t pEn, pInv, pVel, pRel;
  uint16_t pMask;
  uint8_t pedalPin, pedalRef, hhPin, hhRef;
  uint8_t xtalk, xwin, xhold;
  int8_t ref;
  uint8_t gain, fast, rise, autoMul, hhinv, hhopen, kickWin;
  uint16_t late, latek, hpf;
  uint8_t xm[NCH][NCH];
  uint16_t kickAmp[NCH];
};
Saved img;                  // cópia na RAM do que vai para a EEPROM
bool saveDirty = false;     // algum SET mudou um ajuste
uint32_t saveDirtyMs = 0;
int16_t saveIdx = -1;       // byte da EEPROM sendo conferido/gravado (-1 = nada a gravar)

void fillImage() {
  img.magic = SAVE_MAGIC;
  for (uint8_t i = 0; i < NCH; i++) {
    img.pins[i] = PINS[i];
    img.c[i] = {ch[i].enabled, ch[i].decayShift, ch[i].threshold, ch[i].peakWindowUs, ch[i].maskMs, ch[i].maxAmp};
  }
  img.pEn = pedal.enabled; img.pInv = pedal.inverted; img.pVel = pedal.vel; img.pRel = pedal.relMs;
  img.pMask = pedal.maskMs;
  img.pedalPin = PEDAL_PIN; img.pedalRef = PEDAL_REF_PIN; img.hhPin = HH_PIN; img.hhRef = HH_REF_PIN;
  img.xtalk = xtalk; img.xwin = xwinMs; img.xhold = xholdMs; img.ref = refCh;
  img.gain = gain2; img.fast = fastRead; img.rise = riseLvl; img.autoMul = autoMul;
  img.hhinv = hhInv; img.hhopen = hhOpenAlways; img.kickWin = kickWinMs;
  img.late = lateUs; img.latek = lateK; img.hpf = hpfHz;
  memcpy(img.xm, xm, sizeof(xm));
  memcpy(img.kickAmp, kickAmp, sizeof(kickAmp));
}

// Grava aos poucos: só mexe na EEPROM quando ela está livre, e só no byte que mudou.
void saveStep() {
  if (saveIdx < 0 || !eeprom_is_ready()) return;
  for (uint8_t n = 0; n < 8 && saveIdx < (int16_t)sizeof(img); n++, saveIdx++) {
    uint8_t want = ((uint8_t *)&img)[saveIdx];
    if (eeprom_read_byte((uint8_t *)saveIdx) != want) {
      eeprom_write_byte((uint8_t *)saveIdx, want);   // começa a gravar (~3,4 ms) e volta na hora
      saveIdx++;
      return;
    }
  }
  if (saveIdx >= (int16_t)sizeof(img)) {
    saveIdx = -1;
    Serial.println(F("SAVED"));
  }
}

bool loadSaved() {
  eeprom_read_block(&img, (const void *)0, sizeof(img));
  if (img.magic != SAVE_MAGIC) return false;
  for (uint8_t i = 0; i < NCH; i++) {
    PINS[i] = img.pins[i];
    ch[i].enabled = img.c[i].en;
    ch[i].decayShift = constrain(img.c[i].decay, 2, 8);
    ch[i].threshold = constrain(img.c[i].thr, 5, 600);
    ch[i].peakWindowUs = constrain(img.c[i].peak, 500, 10000);
    ch[i].maskMs = constrain(img.c[i].mask, 5, 200);
    ch[i].maxAmp = constrain(img.c[i].max, 20, 1023);
  }
  pedal.enabled = img.pEn; pedal.inverted = img.pInv; pedal.vel = img.pVel; pedal.relMs = img.pRel;
  pedal.maskMs = img.pMask;
  if (img.pedalPin < 14 && img.pedalRef < 14) { PEDAL_PIN = img.pedalPin; PEDAL_REF_PIN = img.pedalRef; }
  if (img.hhPin < 14 && img.hhRef < 14) { HH_PIN = img.hhPin; HH_REF_PIN = img.hhRef; }
  xtalk = img.xtalk; xwinMs = img.xwin; xholdMs = img.xhold; refCh = img.ref;
  riseLvl = img.rise; autoMul = img.autoMul; hhInv = img.hhinv; hhOpenAlways = img.hhopen;
  kickWinMs = img.kickWin; lateUs = img.late; lateK = img.latek;
  hpfHz = img.hpf; hpfTauUs = hpfHz ? 159155UL / hpfHz : 0;
  memcpy(xm, img.xm, sizeof(xm));
  memcpy(kickAmp, img.kickAmp, sizeof(kickAmp));
  gain2 = img.gain;
  fastRead = img.fast;
  return true;
}

void midiSend(uint8_t status, uint8_t a, uint8_t b) {
  midiEventPacket_t e = {(uint8_t)(status >> 4), status, a, b};
  MidiUSB.sendMIDI(e);   // se nenhum programa estiver ouvindo, a biblioteca descarta (não trava)
}

bool hhClosed() { return hhState < 2 && ((hhState == 1) != hhInv); }

void midiHit(uint8_t pad, uint8_t vel) {
  if (!midiOn || pad > 7) return;
  uint8_t note = NOTES[pad];
  if (pad == 4 && (hhOpenAlways || (hhUsed && !hhClosed()))) note = 46;   // chimbal aberto
  midiSend(0x99, note, vel);
  midiSend(0x89, note, 0);
  MidiUSB.flush();
}

uint16_t effThreshold(Channel &k) {
  if (!autoMul) return k.threshold;
  uint16_t t = (uint32_t)k.noise * autoMul / 10 + 2;
  return t > k.threshold ? t : k.threshold;
}

uint16_t readPin(uint8_t pin) {
  if (!fastRead) analogRead(pin);   // descarta a leitura logo após trocar de canal
  return analogRead(pin);
}

void calibrate(uint8_t i) {
  uint32_t sum = 0;
  for (uint8_t n = 0; n < 64; n++) sum += readPin(PINS[i]);
  ch[i].base16 = (sum / 64) * 16;
  ch[i].lp16 = ch[i].base16;
  ch[i].lpUs = micros();
  ch[i].state = IDLE;
  ch[i].envq = 0;
}

// Troca a referência do ADC. O capacitor do AREF leva alguns ms para assentar, então
// descarta umas leituras e mede de novo o repouso de cada canal na escala nova.
void setGain(bool on) {
  gain2 = on;
  analogReference(on ? INTERNAL : DEFAULT);
  for (uint8_t n = 0; n < 8; n++) { analogRead(A0); delay(2); }
  for (uint8_t i = 0; i < NCH; i++) if (ch[i].enabled) calibrate(i);
  Serial.print(F("GAIN:"));
  Serial.println(gain2);
}

// Leitura rápida: com 10 kΩ em série o capacitor interno do ADC carrega em bem menos de 1 µs,
// então a leitura descartada não faz falta, e o ADC a 1 MHz (prescaler 16) ainda dá ~9 bits bons.
// Uma volta pelos canais ligados fica 3 a 4 vezes mais curta e o pico da batida é pego mais perto do topo.
void setFast(bool on) {
  fastRead = on;
  ADCSRA = (ADCSRA & ~0x07) | (on ? 0x04 : 0x05);   // prescaler 16 (~13 us) ou 32 (~26 us)
  for (uint8_t i = 0; i < NCH; i++) if (ch[i].enabled) calibrate(i);
  uint32_t t0 = micros();
  for (uint8_t n = 0; n < 100; n++)
    for (uint8_t i = 0; i < NCH; i++) if (ch[i].enabled) readPin(PINS[i]);
  Serial.print(F("SCAN:"));
  Serial.println((micros() - t0) / 100);
}

bool crosstalkDrop(uint8_t i, uint16_t pamp, uint32_t nowMs, uint16_t &other) {
  other = 0;
  if (kickSeen && kickAmp[i] && nowMs - kickMs <= kickWinMs && pamp < kickAmp[i]) {
    other = kickAmp[i];
    return true;
  }
  bool drop = false;   // regras por par (xm) valem mesmo com a rejeição geral (xtalk) em 0
  uint32_t si = ch[i].tStartUs;
  for (uint8_t j = 0; j < NCH; j++) {
    if (j == i || !ch[j].enabled) continue;
    uint16_t a = 0;
    uint32_t sj = 0;
    if (ch[j].state == PEAK) {
      a = ch[j].peak;
      sj = ch[j].tStartUs;
    } else if (ch[j].state == HOLD) {
      a = ch[j].pending;
      sj = ch[j].tStartUs;
    } else {
      uint32_t el = nowMs - ch[j].lastEmitMs;
      if (el < xwinMs) {
        a = (uint32_t)ch[j].lastAmp * (xwinMs - el) / xwinMs;
        sj = ch[j].lastStartUs;
      }
    }
    if (!a) continue;
    // vibrou depois do outro (pelo começo da vibração, não pelo limiar) e não é bem mais forte
    if (lateUs && risen[i] && risen[j] && (int32_t)(riseUs[i] - riseUs[j]) >= (int32_t)lateUs &&
        (uint32_t)pamp * 100 < (uint32_t)a * lateK) {
      drop = true;
      if (a > other) other = a;
      continue;
    }
    if ((int32_t)(sj - si) > ONSET_SLACK_US) continue;   // começou depois: não pode ser a fonte
    uint8_t pct = xm[j][i] ? xm[j][i] : (j == refCh ? 0 : xtalk);
    if (!pct) continue;
    if ((uint32_t)pamp * 100 < (uint32_t)a * pct) {
      drop = true;
      if (a > other) other = a;
    }
  }
  return drop;
}

void printXtalk() {
  Serial.print(F("XTALK "));
  Serial.print(xtalk);
  Serial.print(' ');
  Serial.print(xwinMs);
  Serial.print(' ');
  Serial.print(xholdMs);
  Serial.print(' ');
  Serial.println(refCh);
}

void finishHit(uint8_t i, uint32_t nowMs) {
  Channel &k = ch[i];
  uint16_t other;
  if (learn) {
    Serial.print(F("XL:"));
    Serial.print(i);
    Serial.print(':');
    for (uint8_t j = 0; j < NCH; j++) {
      if (j) Serial.print(',');
      Serial.print(nowMs - lmaxMs[j] <= 25 ? lmax[j] : 0);
    }
    Serial.println();
    Serial.print(F("XT:"));
    Serial.print(i);
    Serial.print(':');
    for (uint8_t j = 0; j < NCH; j++) {
      if (j) Serial.print(',');
      int32_t d = (int32_t)(riseUs[j] - riseUs[i]);
      if (ch[j].enabled && risen[j] && risen[i] && d > -30000 && d < 30000) Serial.print(d);
      else Serial.print('x');
    }
    Serial.println();
  }
  if ((int8_t)i == refCh) {            // referência: só vira fonte de proteção, nunca toca
    k.lastAmp = k.pending;
    k.lastEmitMs = nowMs;
    k.lastStartUs = k.tStartUs;
  } else if (!crosstalkDrop(i, k.pending, nowMs, other)) {
    long hi = max((long)k.maxAmp, (long)effThreshold(k) + 15);
    long vel = map(k.pending, k.threshold, hi, 1, 127);
    vel = constrain(vel, 1, 127);
    Serial.print(F("PAD:"));
    Serial.print(i);
    Serial.print(':');
    Serial.print(vel);
    Serial.print(':');
    Serial.println(k.pending);
    midiHit(i, vel);
    if (tailOn) {
      tailBusy[i] = true;
      tailMs[i] = nowMs;
      tailAmp[i] = k.pending;
      memset(tailMax[i], 0, sizeof(tailMax[i]));
    }
    k.lastAmp = k.pending;
    k.lastEmitMs = nowMs;
    k.lastStartUs = k.tStartUs;
  } else {
    Serial.print(F("XDROP:"));
    Serial.print(i);
    Serial.print(':');
    Serial.print(k.pending);
    Serial.print(':');
    Serial.println(other);
  }
  k.tMaskMs = nowMs;
  k.state = MASK;
}

void printConfig(uint8_t i) {
  Channel &k = ch[i];
  Serial.print(F("CFG "));
  Serial.print(i);
  Serial.print(F(" en="));
  Serial.print(k.enabled);
  Serial.print(F(" thr="));
  Serial.print(k.threshold);
  Serial.print(F(" peak="));
  Serial.print(k.peakWindowUs);
  Serial.print(F(" mask="));
  Serial.print(k.maskMs);
  Serial.print(F(" decay="));
  Serial.print(k.decayShift);
  Serial.print(F(" max="));
  Serial.print(k.maxAmp);
  Serial.print(F(" base="));
  Serial.println((uint16_t)(k.base16 >> 4));
}

void printPedal() {
  Serial.print(F("CFG 7 en="));
  Serial.print(pedal.enabled);
  Serial.print(F(" vel="));
  Serial.print(pedal.vel);
  Serial.print(F(" mask="));
  Serial.print(pedal.maskMs);
  Serial.print(F(" inv="));
  Serial.print(pedal.inverted);
  Serial.print(F(" rel="));
  Serial.println(pedal.relMs);
  Serial.print(F("PED:"));
  Serial.println(digitalRead(PEDAL_PIN));
}

void applyPedal(const char *name, long val) {
  if (!strcmp(name, "en")) pedal.enabled = val != 0;
  else if (!strcmp(name, "vel")) pedal.vel = constrain(val, 1, 127);
  else if (!strcmp(name, "mask")) pedal.maskMs = constrain(val, 10, 300);
  else if (!strcmp(name, "inv")) pedal.inverted = val != 0;
  else if (!strcmp(name, "rel")) pedal.relMs = constrain(val, 0, 100);
  printPedal();
}

uint8_t lastRaw = 2;

void processPedal(uint32_t nowMs) {
  uint8_t raw = digitalRead(PEDAL_PIN);
  if (raw != lastRaw) {                 // PED:0 = pino ligado ao GND (pedal pisado), PED:1 = solto
    lastRaw = raw;
    Serial.print(F("PED:"));
    Serial.println(raw);
  }
  if (!pedal.enabled) return;
  bool down = (raw == LOW) != pedal.inverted;
  if (!down && pedal.down) pedal.upMs = nowMs;
  if (down && !pedal.down && nowMs - pedal.upMs >= pedal.relMs && nowMs - pedal.lastMs >= pedal.maskMs) {
    Serial.print(F("PAD:7:"));
    Serial.print(pedal.vel);
    Serial.println(F(":0"));
    midiHit(7, pedal.vel);
    pedal.lastMs = nowMs;
    kickMs = nowMs;
    kickSeen = true;
    kickReport = learn;
    for (uint8_t j = 0; j < NCH; j++) kmax[j] = 0;
  }
  pedal.down = down;
}

void processHiHat(uint32_t nowMs) {
  uint8_t raw = digitalRead(HH_PIN) == LOW;
  if (raw != hhRaw) { hhRaw = raw; hhChangeMs = nowMs; }
  if (raw != hhState && nowMs - hhChangeMs >= 8) {
    bool wasClosed = hhClosed();
    hhState = raw;
    Serial.print(F("HH:"));
    Serial.println(hhState);
    if (midiOn) {
      bool closed = hhClosed();
      midiSend(0xB9, 4, closed ? 127 : 0);            // CC4 = posição do pedal do chimbal
      if (closed && !wasClosed && hhUsed) {           // pisou: som de "tchick"
        midiSend(0x99, 44, 80);
        midiSend(0x89, 44, 0);
      }
      MidiUSB.flush();
    }
    if (hhClosed()) hhUsed = true;
  }
}

void applyCommand(char *s) {
  char *tok = strtok(s, " ");
  if (!tok) return;
  if (!strcmp(tok, "GET")) {
    for (uint8_t i = 0; i < NCH; i++) printConfig(i);
    printPedal();
    printXtalk();
    hhState = 2;   // reenvia o estado do pedal do chimbal
    return;
  }
  if (strcmp(tok, "SET")) return;
  char *a = strtok(NULL, " ");
  char *b = strtok(NULL, " ");
  char *c = strtok(NULL, " ");
  char *d = strtok(NULL, " ");
  if (!a || !b) return;
  if (!strcmp(a, "forget")) {      // apaga o que estava guardado
    saveDirty = false;
    saveIdx = -1;
    eeprom_write_word((uint16_t *)0, 0xFFFF);
    Serial.println(F("FORGOT"));
    return;
  }
  if (strcmp(a, "live") && strcmp(a, "scan") && strcmp(a, "learn") && strcmp(a, "tail") && strcmp(a, "midi")) {
    saveDirty = true;              // grava 1,5 s depois do último ajuste
    saveDirtyMs = millis();
  }
  if (!strcmp(a, "live")) {
    live = atol(b) != 0;
    return;
  }
  if (!strcmp(a, "scan")) {
    pinScan = atol(b) != 0;
    strcpy(lastPairs, "x");
    if (!pinScan) pedalPins();
    return;
  }
  // pinos dos pedais (o painel acha com a varredura "SET scan 1"): SET pedalpins <pino> <ref>, SET hhpins <pino> <ref>
  if ((!strcmp(a, "pedalpins") || !strcmp(a, "hhpins")) && c) {
    uint8_t pin = atoi(b), ref = atoi(c);
    if (pin < 14 && ref < 14 && pin != ref) {
      if (a[0] == 'p') { PEDAL_PIN = pin; PEDAL_REF_PIN = ref; }
      else { HH_PIN = pin; HH_REF_PIN = ref; hhState = 2; }
      if (!pinScan) pedalPins();
    }
    return;
  }
  if (!strcmp(a, "learn")) {
    learn = atol(b) != 0;
    for (uint8_t j = 0; j < NCH; j++) lmax[j] = 0;
    return;
  }
  if (!strcmp(a, "kick")) {        // SET kick <canal> <amplitude>  |  SET kick clear  |  SET kick win <ms>
    if (!strcmp(b, "clear")) memset(kickAmp, 0, sizeof(kickAmp));
    else if (!strcmp(b, "win") && c) kickWinMs = constrain(atol(c), 5, 100);
    else if (c) {
      uint8_t t = atol(b);
      if (t < NCH) kickAmp[t] = constrain(atol(c), 0, 1023);
    }
    return;
  }
  if (!strcmp(a, "xm")) {          // SET xm <de> <para> <pct>  |  SET xm clear
    if (!strcmp(b, "clear")) memset(xm, 0, sizeof(xm));
    else if (c && d) {
      uint8_t s = atol(b), t = atol(c);
      if (s < NCH && t < NCH) xm[s][t] = constrain(atol(d), 0, 250);
    }
    return;
  }
  if (!strcmp(a, "xtalk")) { xtalk = constrain(atol(b), 0, 100); printXtalk(); return; }
  if (!strcmp(a, "xwin")) { xwinMs = constrain(atol(b), 5, 250); printXtalk(); return; }
  if (!strcmp(a, "ref")) { refCh = constrain(atol(b), -1, NCH - 1); printXtalk(); return; }
  if (!strcmp(a, "xhold")) { xholdMs = constrain(atol(b), 0, 20); printXtalk(); return; }
  if (!strcmp(a, "fast")) { setFast(atol(b) != 0); return; }
  if (!strcmp(a, "rise")) { riseLvl = constrain(atol(b), 2, 200); return; }
  if (!strcmp(a, "late")) { lateUs = constrain(atol(b), 0, 5000); return; }
  if (!strcmp(a, "latek")) { lateK = constrain(atol(b), 100, 1000); return; }
  if (!strcmp(a, "hpf")) {
    hpfHz = constrain(atol(b), 0, 400);
    hpfTauUs = hpfHz ? 159155UL / hpfHz : 0;     // 1 / (2 pi f), em us
    for (uint8_t i = 0; i < NCH; i++) if (ch[i].enabled) calibrate(i);
    return;
  }
  if (!strcmp(a, "auto")) { autoMul = constrain(atol(b), 0, 100); return; }
  if (!strcmp(a, "tail")) { tailOn = atol(b) != 0; memset(tailBusy, 0, sizeof(tailBusy)); return; }
  if (!strcmp(a, "midi")) { midiOn = atol(b) != 0; return; }
  if (!strcmp(a, "hhinv")) { hhInv = atol(b) != 0; return; }
  if (!strcmp(a, "hhopen")) { hhOpenAlways = atol(b) != 0; return; }
  if (!strcmp(a, "gain")) { if ((atol(b) != 0) != gain2) setGain(atol(b) != 0); return; }
  uint8_t pad = atoi(a);
  if (pad == 7 && c) { applyPedal(b, atol(c)); return; }
  if (pad >= NCH || !c) return;
  long val = atol(c);
  Channel &k = ch[pad];
  if (!strcmp(b, "pin")) {         // SET <peça> pin <0-6>: esta peça passa a ler a entrada A<n>
    PINS[pad] = AN[constrain(val, 0, 11)];
    if (k.enabled) calibrate(pad);
  }
  else if (!strcmp(b, "en")) {
    bool was = k.enabled;
    k.enabled = val != 0;
    if (k.enabled && !was) calibrate(pad);
  }
  else if (!strcmp(b, "thr")) k.threshold = constrain(val, 5, 600);
  else if (!strcmp(b, "peak")) k.peakWindowUs = constrain(val, 500, 10000);
  else if (!strcmp(b, "mask")) k.maskMs = constrain(val, 5, 200);
  else if (!strcmp(b, "decay")) k.decayShift = constrain(val, 2, 8);
  else if (!strcmp(b, "max")) k.maxAmp = constrain(val, 20, 1023);
  printConfig(pad);
}

void readCommands() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (cmdLen) {
        cmd[cmdLen] = 0;
        applyCommand(cmd);
        cmdLen = 0;
      }
    } else if (cmdLen < sizeof(cmd) - 1) {
      cmd[cmdLen++] = c;
    }
  }
}

// Comandos também chegam por MIDI (o celular não abre a serial): SysEx F0 7D <texto do comando> F7,
// por exemplo F0 7D "SET 0 thr 40" F7. 7D = identificador livre (uso pessoal/educacional).
char sx[40];
int8_t sxLen = -1;   // -1 = fora de um SysEx; 0 = esperando o 7D; >0 = guardando o texto (+1)

void sysexByte(uint8_t b) {
  if (b == 0xF0) { sxLen = 0; return; }
  if (sxLen < 0) return;
  if (b == 0xF7) {
    if (sxLen > 1) {
      sx[sxLen - 1] = 0;
      applyCommand(sx);
    }
    sxLen = -1;
    return;
  }
  if (b & 0x80) { sxLen = -1; return; }
  if (sxLen == 0) { sxLen = b == 0x7D ? 1 : -1; return; }
  if (sxLen < (int8_t)sizeof(sx)) sx[sxLen++ - 1] = b;
}

void readMidi() {
  for (uint8_t n = 0; n < 8; n++) {
    midiEventPacket_t e = MidiUSB.read();
    if (!e.header) return;
    uint8_t cin = e.header & 0x0F;
    uint8_t cnt = cin == 0x4 || cin == 0x7 ? 3 : cin == 0x6 ? 2 : cin == 0x5 ? 1 : 0;
    if (!cnt) continue;   // nota, CC etc. de outro aparelho: ignora
    sysexByte(e.byte1);
    if (cnt > 1) sysexByte(e.byte2);
    if (cnt > 2) sysexByte(e.byte3);
  }
}

void process(uint8_t i, uint32_t nowMs, bool tick, bool liveDue) {
  Channel &k = ch[i];
  uint16_t v = readPin(PINS[i]);
  if (hpfHz) {
    uint32_t t = micros();
    uint32_t dt = t - k.lpUs;
    k.lpUs = t;
    if (k.state == IDLE || k.state == MASK) {   // parado durante a batida (PEAK e HOLD)
      if (dt > hpfTauUs) dt = hpfTauUs;
      k.lp16 += ((int32_t)v * 16 - k.lp16) * (int32_t)dt / (int32_t)hpfTauUs;
    }
  }
  uint16_t base = (hpfHz ? k.lp16 : k.base16) >> 4;
  uint16_t amp = v > base ? v - base : 0;
  uint16_t thr = effThreshold(k);

  if (tick && k.envq) { k.envq -= k.envq >> k.decayShift; if (k.envq < 256) k.envq = 0; }

  if (tailBusy[i]) {
    uint32_t el = nowMs - tailMs[i];
    uint8_t b = 0;
    while (b < TAIL_N && el >= TAIL_EDGES[b]) b++;
    if (b < TAIL_N) {
      if (amp > tailMax[i][b]) tailMax[i][b] = amp;
    } else {
      tailBusy[i] = false;
      Serial.print(F("TL:"));
      Serial.print(i);
      Serial.print(':');
      Serial.print(tailAmp[i]);
      Serial.print(':');
      for (uint8_t n = 0; n < TAIL_N; n++) {
        if (n) Serial.print(',');
        Serial.print(tailMax[i][n]);
      }
      Serial.println();
    }
  }

  if (amp < thr) {
    lowMs[i] = nowMs;
    if (k.state == IDLE && nowMs - k.idleMs > 150) {   // chiado em repouso (longe das batidas)
      uint16_t n = k.nwin & 0x7FFF;
      k.nwin = (amp > n ? amp : n) | 0x8000;
    }
  } else if (nowMs - lowMs[i] > STUCK_MS) {
    k.base16 = (int32_t)v * 16;
    k.lp16 = k.base16;
    k.state = IDLE;
    k.envq = 0;
    lowMs[i] = nowMs;
    return;
  }

  if (amp >= riseLvl) {
    if (!risen[i]) {
      risen[i] = true;
      riseUs[i] = micros();
    }
    quietMs[i] = nowMs;
  } else if (risen[i] && nowMs - quietMs[i] > 15) {
    risen[i] = false;
  }

  if (kickReport && nowMs - kickMs <= kickWinMs && amp > kmax[i]) kmax[i] = amp;

  if (learn) {
    if (nowMs - lmaxMs[i] > 25) lmax[i] = 0;
    if (amp > lmax[i]) {
      lmax[i] = amp;
      lmaxMs[i] = nowMs;
    }
  }

  if (live) {
    if (amp > k.liveMax) k.liveMax = amp;
    if (liveDue) {
      Serial.print(F("L:"));
      Serial.print(i);
      Serial.print(':');
      Serial.println(k.liveMax);
      k.liveMax = 0;
    }
  }

  switch (k.state) {
    case IDLE: {   // chaves: a variável local não pode atravessar os outros "case" (sem elas o compilador descartava PEAK/HOLD/MASK)
      uint16_t env = k.envq >> 8;
      if (amp >= thr + env + (env >> 1)) {
        k.peak = amp;
        k.tStartUs = micros();
        k.state = PEAK;
      } else if (amp < thr) {
        k.base16 += ((int32_t)v * 16 - k.base16) / 64;
      }
      break;
    }
    case PEAK:
      if (amp > k.peak) k.peak = amp;
      if (((uint32_t)amp << 8) > k.envq) k.envq = (uint32_t)amp << 8;
      if (micros() - k.tStartUs >= k.peakWindowUs) {
        k.pending = k.peak;
        if (xtalk && xholdMs) {
          k.tMaskMs = nowMs;
          k.state = HOLD;
        } else {
          finishHit(i, nowMs);
        }
      }
      break;
    case HOLD:
      if (((uint32_t)amp << 8) > k.envq) k.envq = (uint32_t)amp << 8;
      if (nowMs - k.tMaskMs >= xholdMs) finishHit(i, nowMs);
      break;
    case MASK:
      if (((uint32_t)amp << 8) > k.envq) k.envq = (uint32_t)amp << 8;
      if (nowMs - k.tMaskMs >= k.maskMs) {
        k.state = IDLE;
        k.idleMs = nowMs;
      }
      break;
  }
}

void pedalPins() {
  for (uint8_t p = 0; p < 14; p++) pinMode(p, INPUT);
  pinMode(PEDAL_REF_PIN, OUTPUT);
  digitalWrite(PEDAL_REF_PIN, LOW);
  pinMode(PEDAL_PIN, INPUT_PULLUP);
  pinMode(HH_REF_PIN, OUTPUT);
  digitalWrite(HH_REF_PIN, LOW);
  pinMode(HH_PIN, INPUT_PULLUP);
}

// Teste de ligação (SET scan 1): descobre em quais pinos digitais (D0 a D13) o pedal está.
// Cada pino vira LOW por vez e os outros ficam com pull-up; os pares que ficam ligados
// saem como "PAIRS:p-q ..." sempre que mudam (pedal pisado = aparece o par; solto = some).
void scanPins() {
  char buf[64];
  uint8_t n = 0;
  buf[0] = 0;
  for (uint8_t p = 0; p < 14; p++) pinMode(p, INPUT_PULLUP);
  for (uint8_t p = 0; p < 14; p++) {
    pinMode(p, OUTPUT);
    digitalWrite(p, LOW);
    delayMicroseconds(30);
    for (uint8_t q = p + 1; q < 14; q++)
      if (digitalRead(q) == LOW && n < 56) n += snprintf(buf + n, sizeof(buf) - n, "%u-%u ", p, q);
    pinMode(p, INPUT_PULLUP);
  }
  if (strcmp(buf, lastPairs)) {
    strcpy(lastPairs, buf);
    Serial.print(F("PAIRS:"));
    Serial.println(buf);
  }
}

void setup() {
  Serial.begin(115200);
  pedalPins();
  ADCSRA = (ADCSRA & ~0x07) | 0x05;  // prescaler 32: ~26 us por leitura
  for (uint8_t i = 0; i < NCH; i++) {
    ch[i] = {false, 5, 40, 4000, 20, 900, IDLE, 0, 0, 0, 0, 0, 0, 0, 0};
  }
  ch[0].enabled = true;
  bool saved = loadSaved();
  pedalPins();
  delay(300);
  if (saved && gain2) { analogReference(INTERNAL); for (uint8_t n = 0; n < 8; n++) { analogRead(A0); delay(2); } }
  if (saved && fastRead) ADCSRA = (ADCSRA & ~0x07) | 0x04;
  for (uint8_t i = 0; i < NCH; i++) if (ch[i].enabled) calibrate(i);
  lastMs = lastLiveMs = millis();
}

void loop() {
  readCommands();
  readMidi();
  if (saveDirty && millis() - saveDirtyMs >= 1500) {
    saveDirty = false;
    fillImage();
    saveIdx = 0;
  }
  saveStep();
  if (pinScan) {
    scanPins();
    delay(20);
    return;
  }

  uint32_t nowMs = millis();
  bool tick = nowMs != lastMs;
  lastMs = nowMs;
  bool liveDue = live && nowMs - lastLiveMs >= 25;
  if (liveDue) lastLiveMs = nowMs;

  processPedal(nowMs);
  processHiHat(nowMs);
  if (kickReport && nowMs - kickMs > kickWinMs) {
    kickReport = false;
    Serial.print(F("XK:"));
    for (uint8_t j = 0; j < NCH; j++) {
      if (j) Serial.print(',');
      Serial.print(kmax[j]);
    }
    Serial.println();
  }
  for (uint8_t i = 0; i < NCH; i++) {
    if (ch[i].enabled) process(i, nowMs, tick, liveDue);
  }
  if (nowMs - noiseWinMs >= 500) {          // fecha a janela de medição do chiado
    noiseWinMs = nowMs;
    for (uint8_t i = 0; i < NCH; i++) {
      Channel &k = ch[i];
      if (!k.enabled) continue;
      if (k.nwin & 0x8000) {
        uint16_t n = k.nwin & 0x7FFF;
        k.noise = n >= k.noise ? n : (uint16_t)(((uint32_t)k.noise * 3 + n) / 4);   // sobe rápido, desce devagar
      }
      k.nwin = 0;
      if (live) {
        Serial.print(F("N:"));
        Serial.print(i);
        Serial.print(':');
        Serial.println(k.noise);
      }
    }
  }
}
