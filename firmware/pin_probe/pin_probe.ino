// Vigia os pinos digitais 2 a 13 (com resistor interno de pull-up) e mostra quais estão ligados ao GND.
// Serve para descobrir em qual pino um pedal ou chave foi ligado. Saída só quando muda:
//   "BAIXOS: 7" (pino 7 ligado ao GND), ou "BAIXOS: nenhum".

const uint8_t FIRST = 2;
const uint8_t LAST = 13;

uint16_t last = 0xFFFF;
uint32_t lastPrint = 0;

void setup() {
  Serial.begin(115200);
  for (uint8_t p = FIRST; p <= LAST; p++) pinMode(p, INPUT_PULLUP);
}

void loop() {
  uint16_t mask = 0;
  for (uint8_t p = FIRST; p <= LAST; p++) {
    if (digitalRead(p) == LOW) mask |= (uint16_t)1 << p;
  }
  if (mask != last || millis() - lastPrint >= 1000) {
    last = mask;
    lastPrint = millis();
    Serial.print(F("BAIXOS:"));
    if (!mask) Serial.print(F(" nenhum"));
    for (uint8_t p = FIRST; p <= LAST; p++) {
      if (mask & ((uint16_t)1 << p)) { Serial.print(' '); Serial.print(p); }
    }
    Serial.println();
  }
  delay(10);
}
