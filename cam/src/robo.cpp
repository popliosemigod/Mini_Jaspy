#include "robo.h"
#include "link.h"
#include <WiFi.h>
#include "driver/i2s.h"
#include "driver/ledc.h"
#include "soc/ledc_struct.h"
#include "freertos/stream_buffer.h"
#include "lwip/sockets.h"
#include <fcntl.h>

// DMA do I2S ocupa RAM INTERNA (so ~300 KB no chip, disputada com Wi-Fi/lwIP).
// Com DMA grande a rede ficava sem memoria e parava de aceitar conexoes.
#define MIC_DMA_COUNT 6
#define MIC_DMA_LEN 256          // 6 x 256 quadros x 8 B = 12 KB (~96 ms)
#define MIC_READ_FRAMES 256
#define SPK_DMA_COUNT 6
#define SPK_DMA_LEN 256          // 6 x 256 x 4 B = 6 KB

// ================= servos =================
// Limites (PAN_MIN.. TILT_MAX) em robo.h: 90 graus +/- 40. Nunca a amplitude total do servo.
#define SERVO_CH_PAN 4    // canais 4/5 usam o timer 2 (camera usa canal/timer 0)
#define SERVO_CH_TILT 5

static volatile float pan_target = SERVO_CENTER, tilt_target = SERVO_CENTER;
static float pan_now = SERVO_CENTER, tilt_now = SERVO_CENTER;
static volatile bool tracking = false;   // so segue rosto durante a conversa (o PC liga com "track 1")

struct Key { int8_t dpan, dtilt; uint16_t ms; };
// "sim" = acenar (tilt), "nao" = balancar (pan). Amplitudes pequenas: o limite de 50..130 sempre vale.
static const Key G_SIM[] = {{0, 12, 220}, {0, -10, 220}, {0, 12, 220}, {0, -10, 220}, {0, 0, 250}};
static const Key G_NAO[] = {{-18, 0, 230}, {18, 0, 230}, {-18, 0, 230}, {18, 0, 230}, {0, 0, 250}};
static const Key G_CURIOSO[] = {{0, 0, 100}, {12, -8, 600}, {0, 0, 400}};
static const Key G_PENSANDO[] = {{8, -10, 500}, {8, -10, 1200}, {0, 0, 400}};  // olha "para cima" pensando
static const Key *volatile g_keys = NULL;
static int g_len = 0;
static float g_base_pan, g_base_tilt;
static volatile bool g_restart = false;

static inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

// Unico ponto que gera o PWM: o limite e reaplicado aqui (defesa contra qualquer bug acima).
static void servo_write(int ch, float deg) {
  deg = (ch == SERVO_CH_PAN) ? clampf(deg, PAN_MIN, PAN_MAX) : clampf(deg, TILT_MIN, TILT_MAX);
  uint32_t us = 500 + (uint32_t)(deg * 2000.0f / 180.0f);
  ledcWrite(ch, us * 16384 / 20000);
}

static void servo_task(void *) {
  int g_i = 0; uint32_t g_next = 0;
  uint32_t last_move = millis();
  bool released = false;
  while (true) {
    if (g_restart) { g_i = 0; g_next = 0; g_restart = false; }
    if (g_keys) {
      // pescoco lento: o proximo passo do gesto so vem depois de o anterior chegar ao destino
      bool chegou = fabsf(pan_target - pan_now) < 0.5f && fabsf(tilt_target - tilt_now) < 0.5f;
      if (millis() >= g_next && (g_i == 0 || chegou)) {
        if (g_i >= g_len) { g_keys = NULL; pan_target = g_base_pan; tilt_target = g_base_tilt; }
        else {
          pan_target = clampf(g_base_pan + g_keys[g_i].dpan, PAN_MIN, PAN_MAX);
          tilt_target = clampf(g_base_tilt + g_keys[g_i].dtilt, TILT_MIN, TILT_MAX);
          g_next = millis() + g_keys[g_i].ms; g_i++;
        }
      }
    } else g_i = 0, g_next = 0;
    float step = g_keys ? SERVO_STEP_GESTURE : SERVO_STEP_TRACK;
    float dp = pan_target - pan_now, dt = tilt_target - tilt_now;
    bool moving = fabsf(dp) > 0.3f || fabsf(dt) > 0.3f || g_keys;
    if (moving) {
      pan_now += clampf(dp, -step, step);
      tilt_now += clampf(dt, -step, step);
      servo_write(SERVO_CH_PAN, pan_now);
      servo_write(SERVO_CH_TILT, tilt_now);
      last_move = millis(); released = false;
    } else if (!released && millis() - last_move > SERVO_RELEASE_MS) {
      ledcWrite(SERVO_CH_PAN, 0);   // sem pulso: servo solto, sem zumbido nem consumo
      ledcWrite(SERVO_CH_TILT, 0);
      released = true;
    }
    delay(20);
  }
}

void robo_set_angles(int pan, int tilt) {
  pan_target = clampf(pan, PAN_MIN, PAN_MAX);
  tilt_target = clampf(tilt, TILT_MIN, TILT_MAX);
}
void robo_set_tracking(bool on) { tracking = on; }
bool robo_tracking() { return tracking; }
int robo_pan() { return (int)pan_now; }
int robo_tilt() { return (int)tilt_now; }

void robo_gesture(const char *name) {
  if (!strcmp(name, "centro")) { g_keys = NULL; robo_set_angles(SERVO_CENTER, SERVO_CENTER); return; }
  const Key *k = NULL; int n = 0;
  if (!strcmp(name, "sim")) { k = G_SIM; n = sizeof(G_SIM) / sizeof(Key); }
  else if (!strcmp(name, "nao")) { k = G_NAO; n = sizeof(G_NAO) / sizeof(Key); }
  else if (!strcmp(name, "curioso")) { k = G_CURIOSO; n = sizeof(G_CURIOSO) / sizeof(Key); }
  else if (!strcmp(name, "pensando")) { k = G_PENSANDO; n = sizeof(G_PENSANDO) / sizeof(Key); }
  if (!k) return;
  // a base do gesto fica longe das bordas para o gesto inteiro caber em 50..130
  g_base_pan = clampf(pan_target, PAN_MIN + 20, PAN_MAX - 20);
  g_base_tilt = clampf(tilt_target, TILT_MIN + 12, TILT_MAX - 12);
  g_len = n; g_restart = true; g_keys = k;
}

void robo_track_face(int cx, int cy, int img_w, int img_h) {
  if (!tracking || g_keys) return;
  int ex = cx - img_w / 2, ey = cy - img_h / 2;
  if (abs(ex) > 25) pan_target = clampf(pan_target - PAN_DIR * ex * 0.04f, PAN_MIN, PAN_MAX);
  if (abs(ey) > 20) tilt_target = clampf(tilt_target + TILT_DIR * ey * 0.04f, TILT_MIN, TILT_MAX);
}

// ================= audio =================
static volatile bool speaking = false;
static volatile int vol_pct = SPK_VOLUME_DEFAULT;   // volume digital em % (teto SPK_VOLUME_MAX)
static volatile uint32_t mic_mute_until = 0;
bool robo_speaking() { return speaking; }

// Amplificador: SD_MODE (GPIO) baixo = shutdown. Desligado sempre que nao esta falando -> sem chiado.
static void amp_enable(bool on) {
#if SPK_SD_MODE >= 0
  digitalWrite(SPK_SD_MODE, on ? HIGH : LOW);
#endif
}

static void i2s_init() {
#if SPK_SD_MODE >= 0
  pinMode(SPK_SD_MODE, OUTPUT);
  amp_enable(false);        // comeca desligado: sem estalo no boot
#endif
  i2s_config_t mic = {};
#if MIC_IS_PDM
  // Microfone PDM da XIAO ESP32-S3 Sense (so o I2S0 tem PDM). Le os 2 canais e usa o que tem sinal.
  mic.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX | I2S_MODE_PDM);
  mic.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
#else
  mic.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX);
  mic.bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT;
#endif
  mic.sample_rate = AUDIO_RATE;
  mic.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
  mic.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  mic.dma_buf_count = MIC_DMA_COUNT;  // DMA fica na RAM interna: manter pequeno (folga vem do buffer na PSRAM)
  mic.dma_buf_len = MIC_DMA_LEN;
  i2s_driver_install(I2S_NUM_0, &mic, 0, NULL);
  i2s_pin_config_t mp = {};
  mp.mck_io_num = I2S_PIN_NO_CHANGE;
#if MIC_IS_PDM
  mp.bck_io_num = I2S_PIN_NO_CHANGE; mp.ws_io_num = MIC_CLK;   // no PDM o clock sai pelo pino WS
  mp.data_out_num = I2S_PIN_NO_CHANGE; mp.data_in_num = MIC_DATA;
#else
  mp.bck_io_num = MIC_SCK; mp.ws_io_num = MIC_WS;
  mp.data_out_num = I2S_PIN_NO_CHANGE; mp.data_in_num = MIC_SD;
#endif
  i2s_set_pin(I2S_NUM_0, &mp);

  i2s_config_t spk = {};
  spk.mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_TX);
  spk.sample_rate = AUDIO_RATE;
  spk.bits_per_sample = I2S_BITS_PER_SAMPLE_16BIT;
  spk.channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT;
  spk.communication_format = I2S_COMM_FORMAT_STAND_I2S;
  spk.dma_buf_count = SPK_DMA_COUNT;
  spk.dma_buf_len = SPK_DMA_LEN;
  spk.tx_desc_auto_clear = true;
  i2s_driver_install(I2S_NUM_1, &spk, 0, NULL);
  i2s_pin_config_t sp = {};
  sp.mck_io_num = I2S_PIN_NO_CHANGE;
  sp.bck_io_num = SPK_BCLK; sp.ws_io_num = SPK_LRC;
  sp.data_out_num = SPK_DIN; sp.data_in_num = I2S_PIN_NO_CHANGE;
  i2s_set_pin(I2S_NUM_1, &sp);
  i2s_zero_dma_buffer(I2S_NUM_1);
  i2s_stop(I2S_NUM_1);      // amplificador comeca dormindo
}

// ---------- Microfone -> PC (porta 82) ----------
// Leitura do I2S e envio pela rede ficam em tarefas separadas, ligadas por um buffer de ~2 s na PSRAM.
// Assim o DMA (que ocupa RAM INTERNA, escassa) pode ser pequeno sem perder audio quando o Wi-Fi engasga.
#define MIC_RB_BYTES (AUDIO_RATE * 2 * 2)   // 2 s de PCM 16 bits
static StreamBufferHandle_t mic_rb = NULL;
static volatile bool mic_client_on = false;
static volatile uint32_t mic_read_samples = 0, mic_sent_bytes = 0, mic_dropped = 0, mic_send_fail = 0;
// acumulados desde o boot (para /stats)
static volatile uint32_t tot_read = 0, tot_sent_pkts = 0, tot_send_fail = 0, tot_dropped = 0, tot_spk_pkts = 0;
static volatile bool echo_test = false;
void robo_set_echo_test(bool on) { echo_test = on; }
bool robo_echo_test() { return echo_test; }
// Frequencia REAL de um timer do LEDC, lida direto dos registradores. Nada do driver: o ledc_get_freq
// derrubava a placa (panico) a cada 'stats' (09/12/2026). Relogio global do S3 (apb_clk_sel):
// 1 = APB 80 MHz, 2 = RC rapido (~17,5 MHz), 3 = XTAL 40 MHz; 0 = nenhum (LEDC zerado).
static uint32_t ledc_hz(int timer) {
  uint32_t sel = LEDC.conf.apb_clk_sel;
  uint32_t div = LEDC.timer_group[0].timer[timer].conf.clock_divider;   // ponto fixo 10.8
  uint32_t res = LEDC.timer_group[0].timer[timer].conf.duty_resolution;
  uint64_t src = LEDC.timer_group[0].timer[timer].conf.tick_sel ? 1000000ULL
               : sel == 1 ? 80000000ULL : sel == 3 ? 40000000ULL : sel == 2 ? 17500000ULL : 0;
  if (!div || !src) return 0;
  return (uint32_t)((src << 8) / (1ULL << res) / div);
}

void robo_stats_json(char *b, size_t n) {
  // Relogio dos servos (timer 2) e do timer 0. No S3 todos os timers do LEDC dividem um relogio global, e
  // suspeitei que a camera o trocasse. Medido em 09/12/2026: nao troca. A camera deste S3 nem usa o LEDC
  // (xclk_hz 0 com ela ligada), os servos ficam em 50 Hz e o global em XTAL (ledc_sel 3). O campo fica como
  // guarda: o teste_pescoco.py nao mexe o pescoco fora de 45..55 Hz.
  snprintf(b, n, "\"mic_lidas\":%u,\"mic_pacotes\":%u,\"mic_falhas_envio\":%u,\"mic_estouros\":%u,"
                 "\"mic_ouvinte\":%d,\"spk_pacotes\":%u,\"falando\":%d,\"eco\":%d,\"volume\":%d,\"volume_max\":%d,"
                 "\"pan\":%d,\"tilt\":%d,\"servo_hz\":%u,\"xclk_hz\":%u,\"ledc_sel\":%u,\"placa\":\"%s\"",
           tot_read, tot_sent_pkts, tot_send_fail, tot_dropped, mic_client_on, tot_spk_pkts, speaking, echo_test,
           vol_pct, SPK_VOLUME_MAX, (int)pan_now, (int)tilt_now, (unsigned)ledc_hz(2), (unsigned)ledc_hz(0),
           (unsigned)LEDC.conf.apb_clk_sel, BOARD_NAME);
}

void robo_mic_stats(uint32_t *read_samples, uint32_t *sent_bytes, uint32_t *dropped) {
  *read_samples = mic_read_samples; *sent_bytes = mic_sent_bytes; *dropped = mic_dropped;
  if (mic_send_fail) LOGF("[mic] %u tentativas de envio falharam (fila do Wi-Fi cheia)\n", mic_send_fail);
  mic_read_samples = 0; mic_sent_bytes = 0; mic_dropped = 0; mic_send_fail = 0;
}

// ---------- filtro passa-altas (biquad, forma direta I) ----------
static float bq_b0, bq_b1, bq_b2, bq_a1, bq_a2;
static float bq_x1[2], bq_x2[2], bq_y1[2], bq_y2[2];
static void hp_design(float fc, float fs) {
  float w0 = 2.0f * PI * fc / fs, c = cosf(w0), al = sinf(w0) / (2.0f * 0.7071f), a0 = 1.0f + al;
  bq_b0 = (1.0f + c) / 2.0f / a0; bq_b1 = -(1.0f + c) / a0; bq_b2 = bq_b0;
  bq_a1 = -2.0f * c / a0; bq_a2 = (1.0f - al) / a0;
}
static inline float hp_biquad(int k, float x) {
  float y = bq_b0 * x + bq_b1 * bq_x1[k] + bq_b2 * bq_x2[k] - bq_a1 * bq_y1[k] - bq_a2 * bq_y2[k];
  bq_x2[k] = bq_x1[k]; bq_x1[k] = x; bq_y2[k] = bq_y1[k]; bq_y1[k] = y;
  return y;
}

static void mic_reader_task(void *) {
  hp_design(250.0f, AUDIO_RATE);
#if MIC_IS_PDM
  typedef int16_t raw_t;
#else
  typedef int32_t raw_t;
#endif
  raw_t *raw = (raw_t *)ps_malloc(MIC_READ_FRAMES * 2 * sizeof(raw_t));
  int16_t *out = (int16_t *)ps_malloc(MIC_READ_FRAMES * sizeof(int16_t));
  while (true) {
    size_t got = 0;
    i2s_read(I2S_NUM_0, raw, MIC_READ_FRAMES * 2 * sizeof(raw_t), &got, portMAX_DELAY);
    int n = got / (2 * sizeof(raw_t));
    mic_read_samples += n; tot_read += n;
    if (!mic_client_on && !link_mic_on()) continue;   // ninguem ouvindo: descarta
    int64_t el = 0, er = 0;
    for (int i = 0; i < n; i++) { el += abs((int32_t)raw[2 * i]); er += abs((int32_t)raw[2 * i + 1]); }
    int ch = (el >= er) ? 0 : 1;    // usa o canal que tem sinal
    bool mute = !echo_test && (speaking || millis() < mic_mute_until);
    // Passa-altas de 4a ordem (2 biquads Butterworth, 250 Hz): remove a deriva DC e o zumbido da
    // alimentacao (120 Hz / 30 Hz medidos). Voz fica com qualidade "telefone" (otima p/ Whisper).
    for (int i = 0; i < n; i++) {
#if MIC_IS_PDM
      float x = (float)raw[2 * i + ch] * MIC_GAIN;
#else
      float x = (float)(raw[2 * i + ch] >> 14);
#endif
      float y = hp_biquad(1, hp_biquad(0, x));
      int32_t s = mute ? 0 : (int32_t)y;
      out[i] = (int16_t)constrain(s, -32768, 32767);
    }
    if (xStreamBufferSend(mic_rb, out, n * 2, 0) < (size_t)(n * 2)) { xStreamBufferReset(mic_rb); mic_dropped++; tot_dropped++; }
  }
}

// Envio por UDP: o PC manda qualquer pacote ("HELLO") para a porta 82 a cada ~1 s; a placa responde
// para esse endereco com pacotes [seq uint32 LE][320 amostras PCM16 = 20 ms]. Sem esperar ACK (TCP
// desabava na rede corporativa com latencia de 100 ms a 1 s); pacote perdido = 20 ms de silencio.
#define MIC_PKT_SAMPLES 320
static void mic_sender_task(void *) {
  int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in me = {};
  me.sin_family = AF_INET; me.sin_port = htons(MIC_PORT); me.sin_addr.s_addr = htonl(INADDR_ANY);
  bind(sock, (sockaddr *)&me, sizeof(me));
  fcntl(sock, F_SETFL, O_NONBLOCK);
  sockaddr_in peer = {};
  uint32_t last_hello = 0, seq = 0;
  uint8_t *pkt = (uint8_t *)ps_malloc(4 + MIC_PKT_SAMPLES * 2);
  char hello[32];
  while (true) {
    sockaddr_in from; socklen_t fl = sizeof(from);
    while (recvfrom(sock, hello, sizeof(hello), 0, (sockaddr *)&from, &fl) > 0) {
      bool novo = !mic_client_on || from.sin_addr.s_addr != peer.sin_addr.s_addr || from.sin_port != peer.sin_port;
      peer = from; last_hello = millis();
      if (novo) {
        xStreamBufferReset(mic_rb); seq = 0; mic_client_on = true;
        LOGF("[mic] PC %s:%u ouvindo (UDP)\n", inet_ntoa(peer.sin_addr), ntohs(peer.sin_port));
      }
      fl = sizeof(from);
    }
    if (mic_client_on && millis() - last_hello > 3000) { mic_client_on = false; LOGF("[mic] PC parou de ouvir"); }
    bool usb_on = link_mic_on();
    if (!mic_client_on && !usb_on) { delay(20); continue; }
    size_t n = xStreamBufferReceive(mic_rb, pkt + 4, MIC_PKT_SAMPLES * 2, pdMS_TO_TICKS(50));
    if (!n) continue;
    if (usb_on) { link_send('M', pkt + 4, n); tot_sent_pkts++; }
    if (!mic_client_on) continue;
    memcpy(pkt, &seq, 4); seq++;
    // Se a fila do Wi-Fi estiver cheia (rede engasgou), espera e tenta de novo em vez de descartar
    for (int tent = 0; tent < 10; tent++) {
      if (sendto(sock, pkt, 4 + n, 0, (sockaddr *)&peer, sizeof(peer)) > 0) { mic_sent_bytes += n; tot_sent_pkts++; break; }
      mic_send_fail++; tot_send_fail++;
      delay(5);
    }
  }
}

// ---------- PC -> alto-falante (UDP, porta 83) ----------
// Pacotes [seq uint32 LE][PCM16 mono 16 kHz]. seq 0 = nova fala; seq 0xFFFFFFFF = fim da fala.
// Um "colchao" de 300 ms na PSRAM absorve os atrasos da rede antes de comecar a tocar.
#define SPK_RB_BYTES (AUDIO_RATE * 2 * 20)   // ate 20 s de fala
#define SPK_PREBUFFER (AUDIO_RATE * 2 * 3 / 10)
static StreamBufferHandle_t spk_rb = NULL;
static volatile bool spk_end = false;
static volatile uint32_t spk_last_rx = 0;

void robo_spk_begin() { xStreamBufferReset(spk_rb); spk_end = false; spk_last_rx = millis(); }
void robo_spk_push(const uint8_t *d, size_t len) {
  spk_last_rx = millis(); tot_spk_pkts++;
  xStreamBufferSend(spk_rb, d, len & ~1, pdMS_TO_TICKS(200));
}
void robo_spk_end() { spk_end = true; }

// ---------- volume ----------
void robo_set_volume(int pct) { vol_pct = constrain(pct, 0, SPK_VOLUME_MAX); LOGF("[spk] volume %d%% (teto %d%%)", vol_pct, SPK_VOLUME_MAX); }
int robo_volume() { return vol_pct; }

// ---------- "Hmmm" sintetizado na placa ----------
// Um "hum" nasal: forma de onda de 1 periodo (harmonicos com pico perto de 260 Hz, como um "m" humano)
// lida numa tabela com o tom descendo devagar, envelope suave e um leve tremor. Sai na hora, sem rede.
#define HMM_TABLE 256
static float hmm_table[HMM_TABLE];
static volatile int hmm_req = -1;          // variante pedida (-1 = nada)
static volatile bool hmm_stop_req = false;

static void hmm_build_table() {
  float peak = 0;
  for (int i = 0; i < HMM_TABLE; i++) {
    float v = 0;
    for (int k = 1; k <= 16; k++) {
      float f = 115.0f * k;
      float a = expf(-powf((f - 260.0f) / 170.0f, 2)) + 0.06f * expf(-powf((f - 1800.0f) / 400.0f, 2)) + 0.15f / k;
      v += a * sinf(2.0f * PI * k * i / HMM_TABLE);
    }
    hmm_table[i] = v;
    if (fabsf(v) > peak) peak = fabsf(v);
  }
  for (int i = 0; i < HMM_TABLE; i++) hmm_table[i] /= peak;
}

struct HmmVoice { float f0_start, f0_end; uint16_t ms; uint8_t bumps; };
static const HmmVoice HMM_VARIANTS[] = {
  {128, 104, 900, 1},    // "hmmmm" descendo
  {120, 112, 1300, 1},   // "hmmmmmm" longo, pensativo
  {135, 118, 700, 1},    // "hm" curto
  {125, 108, 1000, 2},   // "hm-hmm"
  {112, 124, 850, 1},    // "hmm?" subindo
};
#define N_HMM (sizeof(HMM_VARIANTS) / sizeof(HMM_VARIANTS[0]))

void robo_hmm(int variant) {
  if (variant < 0 || variant >= (int)N_HMM) variant = esp_random() % N_HMM;
  hmm_stop_req = false;
  hmm_req = variant;
  robo_gesture("pensando");
}
void robo_hmm_stop() { hmm_stop_req = true; }

// Gera n amostras do hmm; devolve false quando acabou.
static bool hmm_render(int16_t *dst, int n, const HmmVoice &v, uint32_t &pos, float &phase, float &fade) {
  uint32_t total = (uint32_t)v.ms * AUDIO_RATE / 1000;
  const float fade_step = 1.0f / (SPK_FADE_OUT_MS * AUDIO_RATE / 1000);
  for (int i = 0; i < n; i++) {
    if (pos >= total || fade <= 0) { memset(dst + i, 0, (n - i) * 2); return false; }
    float t = (float)pos / total;
    float f0 = v.f0_start + (v.f0_end - v.f0_start) * t;
    float env;
    if (v.bumps == 2) { float u = t < 0.5f ? t * 2.0f : t * 2.0f - 1.0f; env = powf(sinf(PI * u), 0.8f) * (t < 0.5f ? 0.8f : 1.0f); }
    else env = fminf(t / 0.08f, 1.0f) * fminf((1.0f - t) / 0.30f, 1.0f);
    env *= 1.0f + 0.06f * sinf(2.0f * PI * 5.0f * pos / AUDIO_RATE);   // tremor leve
    if (hmm_stop_req) fade -= fade_step;                                // a resposta chegou: some em 80 ms
    phase += f0 * HMM_TABLE / AUDIO_RATE;
    if (phase >= HMM_TABLE) phase -= HMM_TABLE;
    int i0 = (int)phase, i1 = (i0 + 1) % HMM_TABLE; float fr = phase - i0;
    float w = hmm_table[i0] + (hmm_table[i1] - hmm_table[i0]) * fr;
    dst[i] = (int16_t)(w * env * fmaxf(fade, 0) * 11000.0f);
    pos++;
  }
  return true;
}

// Volume + gate de ruido + limitador suave. env_gain sobe de 0 a 1 no fade-in.
static inline int16_t spk_process(int16_t in, float gain) {
  if (in > -SPK_NOISE_GATE && in < SPK_NOISE_GATE) return 0;
  float v = in * gain;
  const float T = 24000.0f;                    // acima disso comprime (nada de estouro/distorcao)
  float a = fabsf(v);
  if (a > T) v = copysignf(T + (a - T) * 0.2f, v);
  return (int16_t)constrain((int32_t)v, -32767, 32767);
}

static void amp_wake(int16_t *st) {
  i2s_start(I2S_NUM_1);                         // clock volta
  memset(st, 0, 1024 * sizeof(int16_t));
  size_t w;
  for (int k = 0; k < 2; k++) i2s_write(I2S_NUM_1, st, 256 * 4, &w, portMAX_DELAY);   // ~32 ms de zeros
  amp_enable(true);                             // SD_MODE alto: amplificador liga ja recebendo silencio
  for (int k = 0; k < 3; k++) i2s_write(I2S_NUM_1, st, 256 * 4, &w, portMAX_DELAY);   // ~48 ms: estabiliza
}

static void amp_sleep(int16_t *st) {
  memset(st, 0, 1024 * sizeof(int16_t));
  size_t w;
  for (int k = 0; k < 2; k++) i2s_write(I2S_NUM_1, st, 256 * 4, &w, portMAX_DELAY);
  delay(SPK_DMA_COUNT * SPK_DMA_LEN * 1000 / AUDIO_RATE + 20);  // espera o DMA esvaziar
  amp_enable(false);                            // SD_MODE baixo: shutdown, chiado zero
  i2s_zero_dma_buffer(I2S_NUM_1);
  i2s_stop(I2S_NUM_1);
}

static void spk_play_task(void *) {
  int16_t *in = (int16_t *)ps_malloc(512 * sizeof(int16_t));
  int16_t *st = (int16_t *)ps_malloc(1024 * sizeof(int16_t));
  hmm_build_table();
  const float fade_in_step = 1.0f / (SPK_FADE_IN_MS * AUDIO_RATE / 1000);
  while (true) {
    size_t avail = xStreamBufferBytesAvailable(spk_rb);
    bool speech_ready = avail >= SPK_PREBUFFER || (spk_end && avail > 0);
    if (!speech_ready && hmm_req < 0) { delay(5); continue; }
    amp_wake(st);
    speaking = true;
    float env = 0;                 // fade-in de toda fala
    bool hmm_on = false; HmmVoice hv = {}; uint32_t hpos = 0; float hphase = 0, hfade = 1;
    while (true) {
      if (hmm_req >= 0) {          // pedido de hmm (inicio ou no meio do silencio)
        hv = HMM_VARIANTS[hmm_req]; hmm_req = -1; hpos = 0; hphase = 0; hfade = 1; hmm_on = true;
        LOGF("[spk] hmmm");
      }
      avail = xStreamBufferBytesAvailable(spk_rb);
      speech_ready = avail >= SPK_PREBUFFER || (spk_end && avail > 0);
      if (hmm_on) {
        if (speech_ready) hmm_stop_req = true;   // a resposta chegou: corta o hmm com fade-out
        bool more = hmm_render(in, 256, hv, hpos, hphase, hfade);
        float g = vol_pct / 100.0f;
        for (int i = 0; i < 256; i++) { int16_t v = spk_process(in[i], g); st[2 * i] = v; st[2 * i + 1] = v; }
        size_t w; i2s_write(I2S_NUM_1, st, 256 * 4, &w, portMAX_DELAY);
        if (!more) { hmm_on = false; hmm_stop_req = false; env = 0; }
        continue;
      }
      size_t got = xStreamBufferReceive(spk_rb, in, 512 * sizeof(int16_t), pdMS_TO_TICKS(30));
      if (got < 2) {
        if (hmm_req >= 0) continue;
        if (spk_end || millis() - spk_last_rx > 1500) break;   // fim da fala (ou PC sumiu)
        continue;
      }
      int n = got / 2;
      float vol = vol_pct / 100.0f;
      for (int i = 0; i < n; i++) {
        if (env < 1.0f) env = fminf(env + fade_in_step, 1.0f);
        int16_t v = spk_process(in[i], vol * env);
        st[2 * i] = v; st[2 * i + 1] = v;
      }
      size_t w;
      i2s_write(I2S_NUM_1, st, n * 4, &w, portMAX_DELAY);
    }
    amp_sleep(st);
    spk_end = false;
    speaking = false;
    mic_mute_until = millis() + 300;
    LOGF("[spk] fim");
  }
}

static void spk_rx_task(void *) {
  int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
  sockaddr_in me = {};
  me.sin_family = AF_INET; me.sin_port = htons(SPK_PORT); me.sin_addr.s_addr = htonl(INADDR_ANY);
  bind(sock, (sockaddr *)&me, sizeof(me));
  uint8_t *pkt = (uint8_t *)ps_malloc(1500);
  static const uint8_t zeros[640] = {0};
  uint32_t expected = 0;
  while (true) {
    int r = recv(sock, pkt, 1500, 0);
    if (r < 4) continue;
    uint32_t seq; memcpy(&seq, pkt, 4);
    spk_last_rx = millis(); tot_spk_pkts++;
    if (seq == 0xFFFFFFFF) { spk_end = true; continue; }
    if (seq == 0) { xStreamBufferReset(spk_rb); spk_end = false; expected = 0; }
    if (seq < expected) continue;  // duplicado/atrasado
    for (uint32_t gap = seq - expected; gap > 0 && gap <= 10; gap--)  // perdidos: preenche com silencio
      xStreamBufferSend(spk_rb, zeros, min(r - 4, (int)sizeof(zeros)), pdMS_TO_TICKS(100));
    expected = seq + 1;
    int len = (r - 4) & ~1;
    xStreamBufferSend(spk_rb, pkt + 4, len, pdMS_TO_TICKS(200));
  }
}

void robo_begin() {
  ledcSetup(SERVO_CH_PAN, 50, 14);
  ledcSetup(SERVO_CH_TILT, 50, 14);
  ledcAttachPin(SERVO_PAN_PIN, SERVO_CH_PAN);
  ledcAttachPin(SERVO_TILT_PIN, SERVO_CH_TILT);
  servo_write(SERVO_CH_PAN, SERVO_CENTER);   // comeca olhando para a frente (meio da faixa)
  servo_write(SERVO_CH_TILT, SERVO_CENTER);
  xTaskCreatePinnedToCore(servo_task, "servo", 4096, NULL, 3, NULL, 0);
  i2s_init();
}

void robo_start_servers() {
  static StaticStreamBuffer_t rb_struct, spk_struct;
  uint8_t *rb_storage = (uint8_t *)ps_malloc(MIC_RB_BYTES + 1);
  mic_rb = xStreamBufferCreateStatic(MIC_RB_BYTES, MIC_PKT_SAMPLES * 2, rb_storage, &rb_struct);
  uint8_t *spk_storage = (uint8_t *)ps_malloc(SPK_RB_BYTES + 1);
  spk_rb = xStreamBufferCreateStatic(SPK_RB_BYTES, 1, spk_storage, &spk_struct);
  xTaskCreatePinnedToCore(mic_reader_task, "mic_rd", 3072, NULL, 7, NULL, 0);
  xTaskCreatePinnedToCore(mic_sender_task, "mic_tx", 4096, NULL, 5, NULL, 0);
  xTaskCreatePinnedToCore(spk_rx_task, "spk_rx", 4096, NULL, 7, NULL, 0);
  xTaskCreatePinnedToCore(spk_play_task, "spk", 4096, NULL, 6, NULL, 0);
}
