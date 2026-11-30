#pragma once
#include <Arduino.h>
#include "placa.h"   // mapa de pinos (XIAO ESP32-S3 Sense por padrao)

// ---------- pescoco (2 servos) ----------
// Os servos NUNCA usam a amplitude total: ficam no meio da faixa, 90 graus +/- 40.
//   PAN  (esquerda/direita, gesto "nao"): 50 a 130
//   TILT (cima/baixo, gesto "sim"):      50 a 130
// O limite e aplicado na escrita do PWM (servo_write), entao nenhum comando, gesto ou rastreio passa dele.
#define SERVO_CENTER 90
#define PAN_MIN  50
#define PAN_MAX  130
#define TILT_MIN 50
#define TILT_MAX 130
// Sem movimento por este tempo, o PWM e cortado: o servo para de "zumbir", economiza bateria e
// para de jogar ruido na alimentacao. Volta sozinho no proximo movimento.
#define SERVO_RELEASE_MS 1500
// Velocidade maxima (graus a cada 20 ms). O dono pediu o pescoco BEM LENTO (11/2026):
// 0.2 = 10 graus/s seguindo o rosto; 0.4 = 20 graus/s nos gestos
#define SERVO_STEP_TRACK  0.2f
#define SERVO_STEP_GESTURE 0.4f

// Se o pescoco seguir o rosto para o lado errado, troque o sinal (1 / -1)
#define PAN_DIR  1
#define TILT_DIR 1

#define AUDIO_RATE 16000
#define MIC_PORT 82   // UDP: PC manda HELLO, placa envia [seq][PCM 16 kHz 16 bits mono]
#define SPK_PORT 83   // UDP: PC envia [seq][PCM 16 kHz 16 bits mono]; seq 0xFFFFFFFF = fim

// ---------- volume (anti-susto) ----------
// O MAX98357A esta com GAIN = 100 kOhm para GND = 15 dB (o MAXIMO). Recomendado: deixar o pino GAIN
// solto (9 dB) e controlar o volume aqui. Volume digital 0..100%, com teto que nenhum comando passa.
#define SPK_VOLUME_DEFAULT 30     // % ao ligar (o antigo SPK_VOLUME 0.25 era "baixo, mas audivel")
#define SPK_VOLUME_MAX     60     // % teto absoluto (com GAIN em 15 dB, 60% ja e bem alto)
#define SPK_FADE_IN_MS     150    // toda fala comeca subindo o volume: sem susto e sem "ploc"
#define SPK_FADE_OUT_MS    80
#define SPK_NOISE_GATE     24     // amostras com |x| menor que isto viram silencio (corta chiado do TTS)

// Ganho digital do microfone PDM (o MSM261 da XIAO sai baixo). 1 = sem ganho.
#define MIC_GAIN 4

void robo_begin();            // servos + I2S (antes do Wi-Fi)
void robo_start_servers();    // servidores de audio (depois do Wi-Fi)
void robo_track_face(int cx, int cy, int img_w, int img_h);  // chamado a cada quadro com rosto
void robo_set_angles(int pan, int tilt);
void robo_set_tracking(bool on);
void robo_gesture(const char *name);  // "sim", "nao", "centro", "curioso", "pensando"
int robo_pan();
int robo_tilt();
bool robo_tracking();
bool robo_speaking();
void robo_set_echo_test(bool on);   // autoteste: mic nao fica mudo durante a fala
bool robo_echo_test();
void robo_spk_begin();                         // fala vinda pelo USB
void robo_spk_push(const uint8_t *d, size_t len);
void robo_spk_end();
void robo_hmm(int variant);                    // "Hmmm" gerado na propria placa (instantaneo, sem rede)
void robo_hmm_stop();                          // corta o "hmmm" (a resposta chegou)
void robo_set_volume(int pct);                 // 0..SPK_VOLUME_MAX
int robo_volume();
void robo_stats_json(char *buf, size_t n);  // trecho JSON (sem chaves) com contadores de audio
void robo_mic_stats(uint32_t *read_samples, uint32_t *sent_bytes, uint32_t *dropped);  // zera ao ler
