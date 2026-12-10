// Teste isolado do pescoco - XIAO ESP32-S3 Sense
//
// Por que existe: o teste_pescoco.py so provava que o angulo INTERNO chegava ao alvo; o pescoco nao se
// mexia mesmo assim (02/12/2026). Aqui nao ha camera, audio nem link: so o PWM dos servos, sempre ligado
// (nunca solta o servo), e a placa MEDE O PROPRIO PINO para provar que o pulso sai de verdade.
//
// Ligacao (igual ao Jaspy):
//   D0 (GPIO1) -> sinal do servo PAN  (esquerda/direita)
//   D1 (GPIO2) -> sinal do servo TILT (cima/baixo)
//   V+ dos servos -> fonte 5-5,5 V propria;  GND da fonte = GND da XIAO
//
// Sequencia (repete para sempre): PAN 90 -> 130 -> 50 -> 90, depois TILT igual. 1 grau a cada 30 ms,
// 2 s parado em cada ponta. Faixa 50..130 (90 +/- 40): a mesma trava do firmware principal.
//
// Comandos pelo monitor serial (115200):  c = centro e para (bom para o multimetro)   s = volta a varrer
//
// Leitura do multimetro em DC no sinal, parado em 90 graus: pulso 1500 us em 20 ms -> ~0,25 V.

#include <Arduino.h>
#include "soc/gpio_periph.h"
#include "soc/io_mux_reg.h"

namespace {

constexpr uint8_t PINO_PAN = 1, PINO_TILT = 2;     // D0, D1
constexpr uint8_t CH_PAN = 4, CH_TILT = 5;         // os mesmos canais do Jaspy (timer 2)
constexpr uint32_t FREQ_HZ = 50, BITS = 14, PERIODO_US = 20000;
constexpr int MIN_G = 50, MAX_G = 130, CENTRO = 90;
constexpr uint32_t PASSO_MS = 30, PAUSA_MS = 2000;

int angulo[2] = {CENTRO, CENTRO};
bool varrendo = true;

uint32_t pulso_us(int graus) { return 500 + (uint32_t)graus * 2000 / 180; }   // igual ao servo_write

void escreve(int eixo, int graus) {
  graus = constrain(graus, MIN_G, MAX_G);
  ledcWrite(eixo ? CH_TILT : CH_PAN, pulso_us(graus) * (1u << BITS) / PERIODO_US);
  angulo[eixo] = graus;
}

// Mede o pulso no proprio pino (entrada ligada junto com a saida do LEDC). Se o fio de sinal estiver em
// curto com GND ou com o V+, ou o pino nao estiver saindo, o numero mostra.
// Retorno: largura do pulso em us; 0 = preso em BAIXO; 99999 = preso em ALTO.
uint32_t mede(uint8_t pino) {
  uint32_t t0 = micros();
  while (digitalRead(pino) == HIGH) if (micros() - t0 > 50000) return 99999;
  while (digitalRead(pino) == LOW)  if (micros() - t0 > 50000) return 0;
  uint32_t a = micros();
  while (digitalRead(pino) == HIGH) if (micros() - t0 > 50000) return 99999;
  return micros() - a;
}

void relata(const char *quando) {
  for (int e = 0; e < 2; e++) {
    uint32_t m = mede(e ? PINO_TILT : PINO_PAN);
    const char *diag = m == 0 ? "  <-- PRESO EM BAIXO (curto com GND ou pino sem sinal)"
                     : m == 99999 ? "  <-- PRESO EM ALTO (curto com V+?)"
                     : (m + 40 < pulso_us(angulo[e]) || m > pulso_us(angulo[e]) + 40) ? "  <-- DIFERENTE do esperado"
                     : "  ok";
    Serial.printf("[%s] %-4s D%d: %3d graus | esperado %4u us | medido no pino %5u us%s\n", quando,
                  e ? "TILT" : "PAN", e, angulo[e], (unsigned)pulso_us(angulo[e]), (unsigned)m, diag);
  }
}

void comandos() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == 'c') { varrendo = false; escreve(0, CENTRO); escreve(1, CENTRO); Serial.println("[cmd] centro, parado"); relata("centro"); }
    if (c == 's') { varrendo = true; Serial.println("[cmd] varrendo de novo"); }
  }
}

// Espera ms atendendo comandos; devolve false se a varredura foi interrompida.
bool espera(uint32_t ms) {
  uint32_t t0 = millis();
  while (millis() - t0 < ms) { comandos(); if (!varrendo) return false; delay(5); }
  return true;
}

bool vai(int eixo, int alvo) {
  Serial.printf("[servo] %s %d -> %d graus\n", eixo ? "TILT" : "PAN", angulo[eixo], alvo);
  while (angulo[eixo] != alvo) {
    escreve(eixo, angulo[eixo] + (alvo > angulo[eixo] ? 1 : -1));
    if (!espera(PASSO_MS)) return false;
  }
  relata("parado");
  return espera(PAUSA_MS);
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(1500);   // tempo para o monitor abrir
  ledcSetup(CH_PAN, FREQ_HZ, BITS);
  ledcSetup(CH_TILT, FREQ_HZ, BITS);
  ledcAttachPin(PINO_PAN, CH_PAN);
  ledcAttachPin(PINO_TILT, CH_TILT);
  PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PINO_PAN]);    // le o pino sem tirar o LEDC dele
  PIN_INPUT_ENABLE(GPIO_PIN_MUX_REG[PINO_TILT]);
  escreve(0, CENTRO);
  escreve(1, CENTRO);
  Serial.println("\n[servo_xiao] teste do pescoco: D0 = PAN, D1 = TILT, faixa 50..130. c = centro, s = varrer");
  delay(500);
  relata("inicio");
}

void loop() {
  comandos();
  if (!varrendo) { delay(20); return; }
  for (int e = 0; e < 2 && varrendo; e++) {
    if (!vai(e, MAX_G) || !vai(e, MIN_G) || !vai(e, CENTRO)) break;
  }
}
