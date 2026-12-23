// Descobre quais terminais do conector do pedal ficam ligados entre si.
// Ligue os 4 terminais do conector aos pinos abaixo (terminal 1 -> D2, 2 -> D3, 3 -> D5, 4 -> D7).
// A cada 20 ms o programa testa todos os pares: coloca um pino em LOW e vê se o outro "cai" junto.
// Saída: "PARES: 1-3 2-4" (pares ligados agora) ou "PARES: nenhum", só quando muda.

const uint8_t PINS[] = {2, 3, 5, 7};
const uint8_t N = sizeof(PINS);

bool connected(uint8_t a, uint8_t b) {
  pinMode(PINS[a], OUTPUT);
  digitalWrite(PINS[a], LOW);
  pinMode(PINS[b], INPUT_PULLUP);
  delayMicroseconds(80);
  bool low = digitalRead(PINS[b]) == LOW;
  pinMode(PINS[a], INPUT_PULLUP);
  return low;
}

uint8_t last = 0xFF;

void setup() {
  Serial.begin(115200);
  for (uint8_t i = 0; i < N; i++) pinMode(PINS[i], INPUT_PULLUP);
}

void loop() {
  uint8_t mask = 0, bit = 0;
  for (uint8_t a = 0; a < N; a++) {
    for (uint8_t b = a + 1; b < N; b++) {
      if (connected(a, b)) mask |= 1 << bit;
      bit++;
    }
  }
  if (mask != last) {
    last = mask;
    Serial.print(F("PARES:"));
    if (!mask) Serial.print(F(" nenhum"));
    bit = 0;
    for (uint8_t a = 0; a < N; a++) {
      for (uint8_t b = a + 1; b < N; b++) {
        if (mask & (1 << bit)) { Serial.print(' '); Serial.print(a + 1); Serial.print('-'); Serial.print(b + 1); }
        bit++;
      }
    }
    Serial.println();
  }
  delay(20);
}
