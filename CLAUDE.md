# Jaspy — robô de mesa XIAO ESP32-S3 Sense + Claude (Mini_Jaspy)

Leia antes de qualquer coisa:
1. **`docs/JASPY.md`** — visão do produto, hardware, pinagem, arquitetura, personalidade e próximas fatias.
2. **`RELATORIO_CONTINUIDADE.md`** — estado atual, protocolo USB, medições, problemas resolvidos e pendências.
3. `historico/conversa_legivel.md` — a conversa de desenvolvimento original (consulte para o porquê de algo).

**Máquina nova?** Siga os "Primeiros passos" no topo do `RELATORIO_CONTINUIDADE.md` (instalar.bat, ponte/.env,
wifi_redes.h, fotos, gravar a placa).

## Regras
- Fale com o usuário em **português do Brasil**. O robô se chama **Jaspy** e fala rústico ("Mestre, tocando música X").
- ⚠️ **O repositório GitHub é PÚBLICO.** Nunca comite: senhas (`cam/src/wifi_redes.h`), chaves (`ponte/.env`),
  fotos de rosto (`fotos_cadastro/`, `cam/data/`), transcript bruto (`historico/*.zip`), gravações de áudio,
  `ponte/oficina/` e `ponte/cache_voz/`. Estão no `.gitignore` e devem continuar lá.
  Nada deste projeto vai para o OneDrive da TOSOLVE/2Solve (pedido do usuário).
- **Placa: Seeed XIAO ESP32-S3 Sense** (câmera + microfone PDM na placa, USB nativa VID 0x303A). Pinos só em
  `cam/src/placa.h`. A Freenove antiga continua no ambiente `freenove_s3_cam`.
- **Servos: nunca a amplitude total.** Faixa 50°–130° (90° ± 40) nos dois eixos, imposta em `servo_write`
  (`cam/src/robo.cpp`). Não aumente esses limites sem o usuário pedir.
- **Economia (máquina de estados):** dormindo, só o microfone fica ligado ouvindo "Jaspy"; câmera, pescoço,
  amplificador e Wi-Fi só acordam com o nome (`Estado` em `ponte/robo.py`, `docs/JASPY.md` §4).
- **Sem componentes novos na estrutura** (nada de botão, RTC ou computador extra). Mobilidade = app companion
  no celular (`docs/APP_COMPANION.md`).
- **Volume:** teto `SPK_VOLUME_MAX` em `cam/src/robo.h`; o amplificador é desligado pelo SD_MODE fora da fala.
- O robô funciona **pelo cabo USB-C** (link binário, `cam/src/link.h` + `ponte/link_usb.py`). Wi-Fi é opcional.
- Firmware: `cam/` (PlatformIO, Arduino-ESP32 **2.0.17** via `espressif32@6.10.0`; não migrar para o core 3.x).
  Gravar: `pio run -t upload` dentro de `cam/` (ambiente padrão `xiao_s3_sense`). **Feche o robo.py antes.**
- Logs da placa: `ponte\.venv\Scripts\python ferramentas\ler_serial.py 40 --reset`.
- Rodar: `ponte\.venv\Scripts\python ponte\robo.py` e dizer "Jaspy, que horas são?".
  Opções úteis: `--texto`, `--silencio 1.2`, `--sem-palavra`, `--falar-no-pc`, `--logs-placa`.
- O que a placa não faz, o PC faz (`ponte/acoes.py`): Chrome, YouTube, música, aula (`ponte/apresentador.py`) e
  tarefas abertas pelo agente Claude Code em `ponte/oficina/`. O Jaspy nunca responde "não posso".
- Não edite `platformio.ini` com `Set-Content` do PowerShell (grava BOM e quebra o PlatformIO).
