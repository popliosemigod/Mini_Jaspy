# Jaspy — robô de mesa com XIAO ESP32-S3 Sense e o Claude como cérebro

Jaspy escuta, vê, fala e mexe o pescoço. Diga **"Jaspy… que horas são?"**, **"Jaspy… o que estou usando?"**,
**"Jaspy… tocar música X"**, **"Jaspy… abrir vídeo X no YouTube"** ou **"Jaspy… faça uma apresentação sobre X e
me explique como professor"**. O que a placa não consegue fazer, ela manda o computador fazer.

Dormindo, só o microfone fica ligado: câmera, pescoço e alto-falante só acordam quando ele ouve "Jaspy".

Visão completa, decisões e próximos passos: [`docs/JASPY.md`](docs/JASPY.md). App no celular (proposta):
[`docs/APP_COMPANION.md`](docs/APP_COMPANION.md).

## Ligações (XIAO ESP32-S3 Sense)

| Módulo | Pino do módulo | Ligar em |
|---|---|---|
| **MAX98357A** (amplificador) | VIN / GND | 5 V regulado / GND |
| | BCLK / LRC / DIN | **D8 / D9 / D10** (GPIO 7 / 8 / 9) |
| | SD | **D2** (GPIO 3) — o firmware desliga o amplificador fora da fala (sem chiado) |
| | GAIN | hoje 100 kΩ → GND (15 dB, o máximo). **Recomendado: deixar solto (9 dB)** |
| | + / − | alto-falante 4–8 Ω |
| **Servo pan** (esquerda/direita) | sinal | **D0** (GPIO 1) |
| **Servo tilt** (cima/baixo) | sinal | **D1** (GPIO 2) |
| Servos | + / − | saída regulada das **2 células 18650** (5–6 V), GND comum com a XIAO |
| Microfone e câmera | — | já estão na placa Sense |

- Os servos ficam **sempre entre 50° e 130°** (90° ± 40). Grave o firmware com os braços dos servos soltos,
  espere irem para 90° e só então encaixe o pescoço olhando para a frente.
- Capacitor de 470–1000 µF junto aos servos. Se o pescoço seguir o rosto para o lado errado, troque
  `PAN_DIR`/`TILT_DIR` em `cam/src/robo.h`.
- Não use cartão microSD (divide os pinos D8–D10 com o amplificador).

## Instalar e rodar (Windows)

1. Rode **`instalar.bat`** (Python, Whisper, voz, verificações). Ele cria `ponte\.env`: coloque a
   `ELEVENLABS_API_KEY` para a voz ElevenLabs (sem chave usa a voz neural grátis do edge-tts).
2. Grave a placa: `cd cam` e `pio run -t upload` (precisa do PlatformIO).
3. Com a XIAO no USB-C:

```
ponte\.venv\Scripts\python ponte\robo.py
```

4. Espere "Jaspy pronto" e fale começando por **"Jaspy"**. Depois de ele responder, você tem 8 s para
   continuar sem repetir o nome.

Opções: `--texto` (digitar), `--silencio 1.2` (responde mais rápido; padrão 2 s), `--sem-palavra` (responde a
tudo), `--modelo sonnet` (mais esperto, mais lento), `--falar-no-pc`, `--logs-placa`, `--autoteste "Jaspy, oi|..."`.

Volume: "Jaspy, mais baixo / mais alto / volume 40". O teto fica em `SPK_VOLUME_MAX` (`cam/src/robo.h`).

Página da câmera (opcional): o Wi-Fi da placa vem desligado; ligue com o comando `wifi 1`. Na rede conhecida, o endereço aparece ao iniciar o `robo.py`. Em qualquer outro
lugar, conecte o celular na rede aberta **"Jaspy-Robo"** e abra `http://192.168.4.1/`.

Detalhes técnicos, medições e pendências: `RELATORIO_CONTINUIDADE.md`.
