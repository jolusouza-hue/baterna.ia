// Diagnóstico do canal 1: captura o sinal bruto do ADC (A0) em volta de uma batida.
// O repouso (baseline) é medido na inicialização; o gatilho é baseline + TRIG_DELTA.
// Saída serial por captura:
//   S,<t0_us>,<dt_us>,<n>,<pre>,<baseline>   cabeçalho
//   v0,v1,...,vn-1                            valores do ADC (0..1023); o gatilho é v[pre]
//   E                                         fim

const uint8_t PIN = A0;
const uint16_t TRIG_DELTA = 30;
const uint16_t N = 700;
const uint8_t PRE = 20;
const uint16_t DEAD_MS = 400;

uint16_t buf[N];
uint16_t ring[PRE];
uint8_t ri = 0;
uint16_t baseline;

void setup() {
  Serial.begin(115200);
  ADCSRA = (ADCSRA & ~0x07) | 0x06;  // prescaler 64: ~52 us por amostra
  delay(300);
  uint32_t sum = 0;
  for (uint16_t i = 0; i < 256; i++) sum += analogRead(PIN);
  baseline = sum / 256;
}

void loop() {
  uint16_t v = analogRead(PIN);
  if (v < baseline + TRIG_DELTA) {
    ring[ri] = v;
    ri = (ri + 1) % PRE;
    return;
  }

  for (uint8_t i = 0; i < PRE; i++) buf[i] = ring[(ri + i) % PRE];
  buf[PRE] = v;
  uint32_t t0 = micros();
  for (uint16_t i = PRE + 1; i < N; i++) buf[i] = analogRead(PIN);
  uint32_t t1 = micros();

  Serial.print(F("S,"));
  Serial.print(t0);
  Serial.print(',');
  Serial.print((t1 - t0) / (N - PRE - 1));
  Serial.print(',');
  Serial.print(N);
  Serial.print(',');
  Serial.print(PRE);
  Serial.print(',');
  Serial.println(baseline);
  for (uint16_t i = 0; i < N; i++) {
    Serial.print(buf[i]);
    Serial.print(i < N - 1 ? ',' : '\n');
  }
  Serial.println(F("E"));
  delay(DEAD_MS);
}
