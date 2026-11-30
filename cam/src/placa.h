#pragma once
// ============================================================================
// Mapa de pinos da placa do Jaspy.
//
// Placa padrao: Seeed Studio XIAO ESP32-S3 Sense (camera OV2640/OV3660 + microfone PDM na placa de
// expansao, 8 MB flash, 8 MB PSRAM, USB nativo). Compilar com o ambiente [env:xiao_s3_sense].
// A placa antiga (Freenove ESP32-S3 WROOM CAM + INMP441) continua em [env:freenove_s3_cam].
// ============================================================================

#if defined(BOARD_FREENOVE_S3_CAM)
// ----------------------------------------------------------------- Freenove (legado)
#define BOARD_NAME "Freenove ESP32-S3 CAM"
#define MIC_IS_PDM 0          // INMP441 (I2S padrao)
#define MIC_SCK  41
#define MIC_WS   42
#define MIC_SD   1
#define SPK_BCLK 47
#define SPK_LRC  21
#define SPK_DIN  14
#define SPK_SD_MODE -1        // sem controle do SD_MODE nessa montagem
#define SERVO_PAN_PIN  38
#define SERVO_TILT_PIN 39
// camera (pinagem ESP32-S3-EYE)
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  15
#define SIOD_GPIO_NUM  4
#define SIOC_GPIO_NUM  5
#define Y9_GPIO_NUM    16
#define Y8_GPIO_NUM    17
#define Y7_GPIO_NUM    18
#define Y6_GPIO_NUM    12
#define Y5_GPIO_NUM    10
#define Y4_GPIO_NUM    8
#define Y3_GPIO_NUM    9
#define Y2_GPIO_NUM    11
#define VSYNC_GPIO_NUM 6
#define HREF_GPIO_NUM  7
#define PCLK_GPIO_NUM  13

#else
// ----------------------------------------------------------------- XIAO ESP32-S3 Sense
//
//  Pino XIAO | GPIO | Uso no Jaspy
//  ----------+------+--------------------------------------------------------------
//  D0        |  1   | servo PAN (pescoco: esquerda/direita, "nao")
//  D1        |  2   | servo TILT (pescoco: cima/baixo, "sim")
//  D2        |  3   | MAX98357A SD_MODE (baixo = amplificador desligado, sem chiado)
//  D3        |  4   | livre
//  D4 / D5   | 5/6  | livres
//  D6 / D7   | 43/44| livres (UART0; o link com o PC e pela USB nativa)
//  D8        |  7   | MAX98357A BCLK
//  D9        |  8   | MAX98357A LRC
//  D10       |  9   | MAX98357A DIN
//
//  Usados pela placa Sense (NAO ligar nada neles): camera (10-18, 38-40, 47, 48),
//  microfone PDM (41 = DATA, 42 = CLK), LED do usuario e CS do microSD (21).
//  D8-D10 sao compartilhados com o slot microSD: nao use cartao SD.
#define BOARD_NAME "XIAO ESP32-S3 Sense"
#define MIC_IS_PDM 1          // microfone MSM261D3526H1CPM da placa Sense
#define MIC_CLK  42
#define MIC_DATA 41
#define SPK_BCLK 7
#define SPK_LRC  8
#define SPK_DIN  9
#define SPK_SD_MODE 3         // GPIO alto = liga (canal esquerdo), baixo = shutdown
#define SERVO_PAN_PIN  1
#define SERVO_TILT_PIN 2
// camera (placa de expansao Sense)
#define PWDN_GPIO_NUM  -1
#define RESET_GPIO_NUM -1
#define XCLK_GPIO_NUM  10
#define SIOD_GPIO_NUM  40
#define SIOC_GPIO_NUM  39
#define Y9_GPIO_NUM    48
#define Y8_GPIO_NUM    11
#define Y7_GPIO_NUM    12
#define Y6_GPIO_NUM    14
#define Y5_GPIO_NUM    16
#define Y4_GPIO_NUM    18
#define Y3_GPIO_NUM    17
#define Y2_GPIO_NUM    15
#define VSYNC_GPIO_NUM 38
#define HREF_GPIO_NUM  47
#define PCLK_GPIO_NUM  13
#endif
