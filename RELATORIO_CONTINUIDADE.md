# Relatório de continuidade — Jaspy (robô de mesa com o Claude como cérebro)

Última atualização: **2026-12-09** (pescoço provado no pino, §0.9; migração para a **XIAO ESP32-S3 Sense**
em 2026-11-30). Repositório:
<https://github.com/popliosemigod/Mini_Jaspy> (**público**). Visão e decisões: **`docs/JASPY.md`**.

> ### ⚡ Primeiros passos na máquina nova
> 1. `git clone https://github.com/popliosemigod/Mini_Jaspy.git` num caminho **curto, sem acentos e
>    fora do OneDrive** (ex.: `C:\Mini_Jaspy`). Rode o **`instalar.bat`** (§11). Ele cria `ponte\.env`:
>    coloque a `ELEVENLABS_API_KEY` (opcional; sem ela a voz é o edge-tts grátis).
> 2. Crie `cam/src/wifi_redes.h` a partir de `cam/src/wifi_redes_exemplo.h` (opcional: Wi-Fi só serve à página da câmera).
> 3. Fotos de cadastro (fora do GitHub) em `fotos_cadastro/` →
>    `python ferramentas/converter_fotos.py fotos_cadastro cam/data`. Sem elas todo mundo vira "Estranho".
> 4. **Grave a XIAO sem botão**: `ponte\.venv\Scripts\python ferramentas\gravar_auto.py` (compila e grava; §0.5).
> 5. **Checagem de 1 minuto**: `ponte\.venv\Scripts\python ferramentas\checagem.py` → "TUDO OK" (§0.6).
> 6. `ponte\.venv\Scripts\python ponte\robo.py` e diga "Jaspy, que horas são?".

---

> **Estado em 09/12/2026 (noite): a placa está com o firmware do Jaspy**, com o vigia em prioridade máxima
> e o relógio dos servos no `stats`. O pescoço foi provado com o firmware oficial (§0.9). Conferência de
> 1 minuto: `ponte\.venv\Scripts\python ferramentas\checagem.py`.
>
> **Pendências abertas: ver "PENDÊNCIAS" logo depois da §0.10** (Jaspy sem resposta às vezes, placa que sai
> do USB, reconhecimento facial, rastreio do rosto).

## 0. Atualização 2026-11-30 — Jaspy na XIAO ESP32-S3 Sense (✅ gravado e ensaiado na placa: §0.5 a §0.8)

Feito sem acesso à placa e sem conseguir compilar no ambiente da nuvem (sem acesso ao registro do
PlatformIO). **Primeira tarefa na máquina: `pio run` em `cam/`, corrigir o que o compilador apontar, gravar e testar.**

### 0.1 Firmware (`cam/`)
- **Placa nova**: `cam/src/placa.h` com a pinagem da XIAO ESP32-S3 Sense (câmera da placa de expansão,
  microfone PDM 41/42) e da Freenove antiga. `platformio.ini` com dois ambientes: `xiao_s3_sense` (padrão,
  board `seeed_xiao_esp32s3`, 8 MB, partições `particoes_8MB.csv` com app de ~6,9 MB) e `freenove_s3_cam`.
- **Pinos XIAO**: servo pan D0 (GPIO 1), tilt D1 (GPIO 2), MAX98357A SD_MODE D2 (GPIO 3), BCLK D8 (7),
  LRC D9 (8), DIN D10 (9). Não usar microSD (D8–D10 compartilhados).
- **Microfone PDM** no I2S0 (`I2S_MODE_PDM`, 16 bits, lê os 2 canais e usa o que tem sinal), ganho digital
  `MIC_GAIN` (4) antes do mesmo passa-altas de 250 Hz. **Calibrar `MIC_GAIN`** olhando o `--nivel` do robo.py.
- **Link USB**: a XIAO usa a USB nativa (Serial = HWCDC, VID 0x303A). `link.cpp` ajusta buffers/timeout só se a
  classe tiver o método (SFINAE). `link_usb.py` acha 0x303A ou 0x1A86 e **reabre a porta sozinho** quando a
  placa reinicia (a USB nativa some e volta).
- **Servos limitados a 50°–130°** (90 ± 40) em `servo_write`; gestos menores ("sim" ±12° no tilt, "não" ±18° no
  pan), gesto novo "pensando"; velocidade limitada; PWM cortado após 1,5 s parado.
- **Áudio anti-susto**: SD_MODE desliga o amplificador fora da fala (chiado zero em repouso), fade-in de 150 ms,
  teto de volume (`SPK_VOLUME_MAX` 60%, padrão 30%), gate de ruído e limitador. Comandos `volume N`, `hmm [v]`,
  `hmm_stop`. O GAIN continua em 15 dB no hardware: **recomendado soltar o resistor (9 dB)**.
- **"Hmmm" sintetizado na placa** (tabela de onda nasal, 5 variações), sai na hora e inclina a cabeça.
- Rótulos de rosto: **"Mestre"** / **"Estranho"** (fonte ganhou M, E, s, h). Hostname `jaspy`, rede própria `Jaspy-Robo`.

### 0.2 Ponte (`ponte/`)
- `robo.py`: persona Jaspy (rústica, ≤ 15 palavras, "Mestre"/"Estranho", nunca "não posso"), JSON com `acao`.
  Palavra **"Jaspy"** obrigatória (Whisper `tiny` confere em paralelo; `--sem-palavra` desliga), janela de 15 s
  sem repetir o nome (era 8 s; §0.6). Frase fecha com **2 s de silêncio** (`--silencio`), mas a transcrição começa com 0,7 s.
  "Hmmm" na placa no fim do silêncio e a cada ~5 s se demorar. Respostas locais (hora, data, volume, tocar
  música, abrir no YouTube, pausar) sem passar pelo Claude. Sem internet: frase de aviso. Processo do Claude
  reiniciado a cada 30 turnos (§9.4).
- `voz.py`: ElevenLabs → edge-tts → Maria (offline), cache de frases, corte de graves para o alto-falante.
- `acoes.py`: Chrome, YouTube (yt-dlp instalado sozinho), Google, teclas de mídia, volume, **agente Claude Code**
  em segundo plano (`ponte/oficina/`, ferramentas aprendidas em `oficina/ferramentas/INDICE.md`).
- `apresentador.py`: aula em slides (Claude gera o conteúdo, HTML local em 127.0.0.1:8765, Jaspy narra e avança).
- Resolve parte do §9.1 (disparos falsos): sem "Jaspy" a frase é ignorada.

### 0.3 Máquina de estados econômica (mesmo dia, depois)
- DORMINDO = só o microfone. Câmera só acorda depois do "Jaspy" (antes acordava com qualquer voz) e dorme
  8 s após o uso; foto só vai ao Claude em pergunta visual. Rastreio de rosto desligado no boot e ao dormir;
  pescoço volta ao centro e solta o PWM. **Wi-Fi da placa desligado no boot** (`wifi 1` liga).
  Classe `Estado` no `robo.py`; detalhes em `docs/JASPY.md` §4.
- Removidos do plano, a pedido do usuário: botão físico, RTC e qualquer computador extra na base
  (a estrutura não comporta mais componentes). Mobilidade será pelo **app companion no celular**
  (`docs/APP_COMPANION.md`).

### 0.4 Testar nesta ordem
1. `pio run -t upload` → `ler_serial.py 40 --reset`: boot, "Sensor PID", "Pronto! Link USB ativo".
2. `robo.py --nivel --sem-palavra`: nível do microfone; ajustar `MIC_GAIN` se a fala ficar perto do ruído.
3. Alto-falante: ouvir "Jaspy pronto"; confirmar **silêncio total em repouso** (SD_MODE) e volume confortável.
4. Servos sem o braço: `servo 50 50`, `servo 130 130`, `gesture sim`, `gesture nao` (devem parar nos limites).
5. Máquina de estados: falar sem "Jaspy" não deve acordar a câmera (`stats` → `camera:0`) nem mexer o pescoço.
6. Conversa completa e ações (música, YouTube, aula, uma tarefa simples para o agente).

### 0.5 Primeira gravação e ensaio na XIAO (30/11/2026, MAC `94:A9:90:DF:61:58`)

**Gravar sem botão:** `python ferramentas/gravar_auto.py` (compila e grava; `--sem-compilar` só grava).
Ele espera a placa aparecer como `303A:1001`, manda na hora a sequência DTR/RTS que segura o chip em modo de
gravação e chama o esptool. Precisa do **esptool ≥ 4.6** (`pip install "esptool>=4.8,<5"`): o 4.5.1 do
PlatformIO não desliga o watchdog do chip na USB nativa e a gravação caía em ~9 s. Com este firmware a placa
regrava sozinha (medido 2×, ~40 s cada). Só a 1ª vez, vindo de um firmware com TinyUSB, precisou de um
replugue do cabo (sem BOOT).

| Teste | Resultado medido |
| --- | --- |
| Boot e autoteste de rosto | ✅ 0,61 / 0,92 / 0,58 → Mestre; RAM interna livre 108 KB (câmera dormindo) |
| Comandos PC → placa | ✅ 10 de 10 `stats`, 0 quadros corrompidos (**depois** de mandar cada quadro numa escrita só, `link.cpp`) |
| Microfone PDM | ✅ 16.005 amostras/s; silêncio: RMS 30, pico 238. `MIC_GAIN` ainda não calibrado com voz |
| Câmera | ✅ OV3660, acorda em 382 ms; 6 de 6 fotos (~8 KB) em 0,1–0,2 s; ~10 fps com o detector |
| Servos (só o PWM, sem medir o movimento físico) | ✅ `servo 70 90` → 70; 70→110 percorreu 35° em 3,5 s (10°/s); `servo 20 170` → **50 / 130** (limite); `sim` e `nao` mexem tilt e pan |
| "Hmmm" | ✅ `falando=1` durante o som; não conferido de ouvido |
| Conversa (`robo.py --texto`) | ✅ hora local em 0,1 s; "o que você está vendo" com foto em 2,6 s; pergunta livre em 1,1 s; estados DORMINDO→ATENTO→FALANDO→CONVERSA→DORMINDO |
| Voz | edge-tts (sem chave ElevenLabs): 2–5 s para sintetizar cada fala |

Correções deste ensaio: escrita única por quadro (`cam/src/link.cpp`); leitor do PC que se ressincroniza
quando um quadro chega estragado e foto com nova tentativa (`ponte/link_usb.py` — antes, uma foto corrompida
calava todas as respostas seguintes); `claude` achado também dentro da extensão do VS Code
(`acoes.achar_claude`); pescoço lento (`SERVO_STEP_*` 0,2/0,4 = 10/20 °/s, pedido do dono) e cada passo de
gesto espera o anterior chegar.

### 0.6 Ensaio por voz (30/11/2026, à noite)

**Checagem de 1 minuto antes de qualquer sessão:** `ponte\.venv\Scripts\python ferramentas\checagem.py`
(feche o robo.py). Mede link, comandos, microfone, câmera, **alto-falante pelo próprio microfone da placa**
(modo eco: o bipe precisa sair bem acima do silêncio) e pescoço. Última saída: TUDO OK — 10/10 comandos,
3/3 fotos, bipe 1 kHz a 30% = nível 218 contra silêncio 12, pan 90→109→90.

| Teste por voz (`robo.py`, sem `--texto`) | Resultado medido |
| --- | --- |
| Palavra "Jaspy" | ✅ acorda (DORMINDO→ATENTO), "Hmmm" na placa, câmera acorda em 382 ms |
| Transcrição | ✅ "Jaspy, boa noite.", "Jaspy, tocar November Rain." corretas; ruído/música viram "" e são ignorados |
| Resposta | ✅ Claude (haiku) 0,9–1,1 s; repertório local (música, "Jaspy." → "sim?") 0,0 s |
| Fim da fala → resposta pronta | 1,1–2,8 s (a 1ª da sessão: 6,1 s); + 1,7–2,6 s de edge-tts até começar a falar |
| Alto-falante | ✅ voz "perfeita" para o dono **depois de corrigir a fiação do MAX98357A** (antes: placa tocava, nada saía; bipe = silêncio no microfone) |
| Música | ✅ abriu o YouTube no PC; a 1ª vez levou 7 s porque instalou o yt-dlp |

**Problemas e correções:**
- **Amplificador sem som** = fiação (o software tocava os pacotes até o fim). Diagnóstico sem ouvido: modo eco
  + bipe e medir o nível no microfone da placa (agora no `checagem.py`).
- **Janela de conversa fechava no meio da frase** (8 s contados do fim da resposta). Agora a voz que começa
  dentro da janela a mantém aberta até a frase acabar (`Estado.voz_comecou`), e o padrão é 15 s (`--janela`).
- **Entrada da USB nativa travou uma vez** (a placa mandava log, mas não recebia comandos; foi no momento em
  que a fiação foi mexida, causa não confirmada). Agora o `link_usb.py` vigia: microfone pedido e parado
  há 8 s + `stats` sem resposta → **reinicia a placa pelo cabo** (`reiniciar_placa`, RTS com DTR reescrito —
  no Windows o RTS sozinho não reiniciava). Ensaiado com trava simulada: reiniciou em 11 s, microfone de volta
  20 s depois (boot com cadastro do rosto ≈ 20 s). O `robo.py` faz o mesmo se a placa não responder ao abrir.
- `instalar.bat` instala também o `esptool>=4.8` (gravação sem botão).

**Falta:** servos com o pescoço montado (sentido `PAN_DIR/TILT_DIR`), calibrar `MIC_GAIN` falando
(`--nivel`), chiado em repouso conferido de ouvido, aula e agente por voz, chave ElevenLabs (voz mais rápida).

### 0.7 Música no alto-falante do Jaspy (02/12/2026)

- **"Toca X" agora sai pelo robô** (`MusicaNoRobo` em `ponte/acoes.py`): yt-dlp acha o áudio, o ffmpeg do
  `imageio-ffmpeg` converte para PCM 16 kHz e o PC manda pelo cabo, 1 s à frente do tempo real. Filtro:
  pula o silêncio de abertura do vídeo (Roots: 10 s mudos), corta < 150 Hz e normaliza (`dynaudnorm`; o áudio
  do YouTube vinha com RMS ~1.500/32.767). "No YouTube/no computador/vídeo" continua abrindo no Chrome.
- Medido no microfone da placa (volume 30%): tocando 245, pausado 52, retomado do segundo 10 = 199, parado 54.
  Ao vivo: "Jaspy, parar música e procurar no Google..." foi ouvido **por cima da música**.
- Durante a música o microfone fica aberto (eco); "Jaspy, ..." pausa, ele responde e a música volta do ponto;
  "para/pausa" param, "continua" retoma, "parar a música e ..." para de vez. A janela de conversa não vale
  enquanto toca (a letra não vira pedido). `robo.py` desliga o eco ao abrir.
- Corrigidos no mesmo ensaio: volume nas duas ordens ("aumenta o seu volume", "volume para 100");
  "no YouTube"/"no seu alto-falante" saem da busca; `is_visual` por palavra inteira (antes "foto" em
  "procurar a foto de X" tirava foto: +8 s); prompt sabe que o pescoço já segue o rosto (antes abriu uma
  tarefa para "programar" o rastreio) e prefere a ação direta à "tarefa" lenta.
- **Pescoço não se mexe** com PWM 50→129 / 60→119 saindo (`ferramentas/teste_pescoco.py`, que anuncia cada
  movimento em voz alta). Placa não reinicia durante o teste. Suspeita: GND comum entre o regulador das 18650
  e a XIAO, ou fio de sinal fora do D0/D1. **Não resolvido.**
- Placa travou uma vez na abertura da porta ("dispositivo não está funcionando") e só voltou com replugue;
  desabilitar/habilitar o dispositivo no Windows **piorou** (ele some). Não repetir isso.

### 0.8 Vigia de hardware, câmera no PC e pendências (02/12/2026, madrugada)

**Feito:**
- **Vigia de hardware na placa** (`cam/src/link.cpp`): watchdog do RTC (`wdt_hal`, o `soc/rtc_wdt.h` do core
  2.0.17 não compila no S3) alimentado enquanto o PC conversa. PC mudo por 10 s → **reinício total do chip**
  (a porta some e volta no Windows, como num replugue). O PC manda `oi` a cada 1,5 s e `tchau` ao sair
  normalmente (desarma); `reinicio_total` força (teste). Ensaiado: `reinicio_total` → porta sumiu e voltou em
  6 s; cliente puxando fotos **morto à força** → placa se reiniciou sozinha (boot_motivo 7) e respondeu.
- O firmware registra o motivo do reinício (`[boot] motivo do reinicio`, `boot_motivo` no `stats`); o robo.py
  mostra ao conectar. Escrita no PC com prazo de 1 s; saída educada do robo.py (`ponte/.parar` ou Ctrl+C);
  robo.py espera o boot (~20 s) antes de reiniciar a placa.
- **Câmera ao vivo no computador** pelo cabo, sem Wi-Fi: "Jaspy, abre a câmera" → janela própria maximizada
  (`127.0.0.1:8766`), imagem ampliada para a tela, 2–3 quadros/s (320×240).

**Como a placa travava (3× nesta noite, só voltava replugando):** Windows com a porta presente, mas
"dispositivo não está funcionando"; nem o esptool alcançava o chip. Duas vezes logo depois de matar o
robo.py com a câmera mandando imagem; uma com o Jaspy rodando (~14 s após acordar com a câmera). Causa raiz
**não confirmada** — o vigia trata a consequência.

**O próprio vigia causou um laço de reinícios (02/12/2026, noite):** criado com prioridade 2 no núcleo 1, ele
ficava sem CPU enquanto o reconhecimento facial (`vision_task`, prioridade 5, sem pausa com a câmera ligada)
rodava; o watchdog não era alimentado e a placa reiniciava ~14 s depois de cada "Jaspy" (log 01:01:07 e
01:02:07). Em seguida o vigia do PC (`link_usb.py`) reiniciava a placa **no meio do boot** — 15 vezes numa
noite. Correções: vigia com **prioridade máxima** (`configMAX_PRIORITIES - 1`; só faz uma conta a cada 0,5 s);
o PC só reinicia a placa se ela estiver **totalmente muda** (nenhum quadro em 8 s, não só o microfone), e ao
reabrir a porta espera 30 s e registra o motivo do reinício. **Gravado em 09/12/2026.** Ensaiado: câmera
ligada por 66 s com o PC conectado (vigia armado), sem reinício (`uptime` contínuo de 128 s a 216 s). Ainda
não reensaiado depois da correção: `reinicio_total`.

### 0.9 Pescoço provado no pino e com o firmware oficial (09/12/2026)

**Servos, fiação e pinos D0/D1 estão bons.** O firmware isolado `ferramentas/servo_xiao` tem só os dois
servos, sem câmera, áudio nem link. Ele usa a mesma configuração do Jaspy (D0/D1, LEDC canais 4/5 no timer
2, 50 Hz, 14 bits, mesma fórmula de pulso), varre 50°→130°→50° sem parar e **mede o pulso no próprio pino**
(entrada ligada junto com a saída do LEDC; acusa pino preso em alto ou baixo). O dono viu os dois servos
mexendo. Medido:

| Ângulo | Pulso previsto | PAN (D0) medido | TILT (D1) medido |
| ------ | -------------- | --------------- | ---------------- |
| 50°    | 1055 µs        | 1055 µs         | 1055 µs          |
| 90°    | 1500 µs        | 1499 µs         | 1498–1499 µs     |
| 130°   | 1944 µs        | 1942 µs         | 1944 µs          |

**Com o firmware oficial do Jaspy (22:53–22:56), o pescoço também mexe.** O `ferramentas/teste_pescoco.py`
rodou em duas rodadas, com o Jaspy anunciando cada movimento: câmera dormindo e câmera ligada (como na
conversa). Os sete movimentos chegaram ao alvo nas duas. Na rodada com a câmera, a própria câmera da cabeça
fotografou cada posição, e a cena mudou em cada uma:

| Comando  | O que a câmera da cabeça viu         |
| -------- | ------------------------------------ |
| PAN 50°  | a porta                              |
| PAN 130° | a bancada (monitor e impressora 3D)  |
| TILT 60° | o teto                               |
| TILT 120°| a frente do robô                     |

Relógio real dos servos, lido dos registradores do LEDC (`servo_hz` e `ledc_sel` no `stats`):

| Câmera   | Servos | Relógio global do LEDC | Timer 0 do LEDC |
| -------- | ------ | ---------------------- | --------------- |
| dormindo | 50 Hz  | XTAL 40 MHz            | 0 (sem uso)     |
| ligada   | 50 Hz  | XTAL 40 MHz            | 0 (sem uso)     |

**Hipótese descartada pela medição:** no S3 todos os timers do LEDC dividem um relógio global. O Arduino
2.0.17 põe os servos no XTAL, e suspeitei que a câmera, ao acordar, trocasse esse relógio para o APB. A
câmera deste S3 **não usa o LEDC** (timer 0 em zero com ela ligada), então não há conflito. Mesmo assim o
`teste_pescoco.py` passou a conferir `servo_hz` antes de mexer: fora de 45..55 Hz ele não mexe.

Consequência: servos, fiação, pinos e firmware estão bons hoje. **O pescoço parado de 02/12 não tem causa
encontrada**; o mais provável é a alimentação ou a fiação daquele dia (não confirmado). O
`teste_pescoco.py` antigo só provava o ângulo calculado (`pan_now`), não o movimento.

Cuidado: `ledc_get_freq()`, do driver do LEDC, **derrubava a placa** (pânico) a cada `stats`. O relógio é
lido direto dos registradores (`ledc_hz()` em `cam/src/robo.cpp`).

- Teste oficial: `ponte\.venv\Scripts\python ferramentas\teste_pescoco.py [--camera] [--so-medir]`.
  `--camera --fotos PASTA` tira uma foto por posição. Use uma pasta fora do repositório: as fotos mostram o
  cômodo e as pessoas.
- Gravar o teste isolado: `ponte\.venv\Scripts\python ferramentas\gravar_auto.py --projeto ferramentas\servo_xiao`
- Ler as medições: `ponte\.venv\Scripts\python ferramentas\ler_servo.py [segundos] [c|s]`. `c` para no
  centro (multímetro em DC no sinal: ~0,25 V); `s` volta a varrer.
- Voltar ao Jaspy: `ponte\.venv\Scripts\python ferramentas\gravar_auto.py`

Outros fatos do dia:
- O controle de aplicativos do Windows passou a bloquear o `pio.exe`. O `gravar_auto.py` agora compila pelo
  python do PlatformIO (`~\.platformio\penv\Scripts\python.exe -m platformio`).
- O "Dispositivo USB Desconhecido (Falha na Solicitação de Descritor)", código 43, na porta 3 do hub USB é a
  **USB Camera da bancada** (em falha desde 07/12/2026), **não a XIAO**. A XIAO fica numa porta direta do
  notebook (COM13).
- A XIAO ficou fora do barramento USB (sem nenhum aviso no Windows, nem de erro) até 22:17:32. No mesmo
  segundo em que voltou, o `gravar_auto.py`, que esperava desde 22:12, a encontrou e gravou sem comando.

### 0.10 Rastreio do rosto — preparado, ainda não validado (09/12/2026)

O firmware já segue o rosto com o rastreio ligado (`track 1`, `robo_track_face` em `cam/src/robo.cpp`):

- zona morta de 25 px na horizontal e 20 px na vertical;
- 0,04 grau por pixel de erro, no máximo 10 graus/s, sempre dentro de 50..130.

As fotos da §0.9 conferem as direções: PAN maior desliza a cena para a direita na imagem; TILT 60 olha o
teto e TILT 120 olha à frente.

- O status de rostos (`faces`) passou a trazer `cx`/`cy`: o centro do maior rosto no quadro de 320×240, ou
  -1 sem rosto.
- `ferramentas/teste_seguir.py [segundos] [--fotos PASTA_FORA_DO_REPO]` liga câmera e rastreio.
  - A cada ~0,5 s mede a distância do rosto ao centro e o ângulo do pescoço.
  - No fim, diz se o rosto chegou mais perto do centro depois de a cabeça girar. É a prova física de que a
    direção está certa.
- **Única rodada (23:04–23:06): nenhum rosto em 75 s** (143 amostras), então o pescoço ficou parado.
  - As fotos mostram por quê: em 90/90 a câmera apontava para o teto, a porta e a janela, sem ninguém no
    quadro.
  - **O rastreio não foi validado.**
  - 8 de 151 respostas se perderam no cabo (~5 %), mais um dado para a pendência 1.

## ⚠️ PENDÊNCIAS (pedido do dono, 02/12/2026; atualizado 09/12) — retomar por aqui

**Estado:** a placa está com o firmware do Jaspy (09/12). Pescoço resolvido (item 4).

1. **Às vezes o Jaspy não responde nada, ou para de processar.** Nunca pode acontecer. Sintomas vistos:
   frase captada que vira transcrição vazia (`""`) e é descartada; microfone que para de chegar
   (`reconectando ao microfone`); placa muda (travamento acima). Próximo passo: rodar com `--salvar-audio` e
   anotar cada frase sem resposta (o que foi dito × o que o Whisper ouviu × o que o log mostra); garantir que
   TODA frase com "Jaspy" ganhe uma resposta falada, nem que seja "Mestre, não entender. Repetir.".
   **Pista (09/12):** com a câmera ligada e fotos passando pelo cabo, o `stats` ficou ~10 s sem resposta,
   e a placa **não** reiniciou. Respostas que se perdem no cabo sob carga da câmera são suspeitas.
2. **Nunca mais depender de replugar o cabo.** O vigia de hardware (§0.8) foi ensaiado com o reinício forçado
   e com o programa morto à força, mas **ainda não com um travamento real do USB**. Validar no uso: se a placa
   travar, o log tem que mostrar `[vigia] PC mudo` e a placa voltar sozinha em ~20 s. Se não voltar, investigar
   a causa raiz (energia? HWCDC? câmera) — replugue não é solução aceita. O vigia em prioridade máxima foi
   gravado em 09/12 e aguentou 66 s de câmera ligada sem reinício. **Em 09/12 o problema foi outro:** a placa estava fora
   do barramento USB, sem nenhum nó no Windows, então nenhum programa no PC a alcança. Quando ela está no
   barramento, o `gravar_auto.py` a acha sozinho no mesmo segundo. Falta descobrir **por que ela sai do
   barramento**.
3. **Reconhecimento facial — ajustar** (funciona: reconhece o dono como Mestre e outras pessoas como Estranho).
   Medido: semelhança do dono 0,56–0,64 com limiar `MATCH_THRESHOLD 0.55` (perto demais: o dono já saiu como
   "Estranho 0,51/0,53" em alguns quadros) e metade dos quadros sem rosto ("nenhum rosto"). Ideias: mais fotos
   de cadastro (ângulos/luz da mesa), média de vários quadros antes de decidir, revisar o limiar.
4. ✅ **Pescoço — resolvido em 09/12.** Mexe com o firmware oficial, com a câmera dormindo e ligada,
   provado pela câmera da cabeça (§0.9). A causa do defeito de 02/12 não foi encontrada.
5. Menores: busca de música leva palavras extras ("aí uma sepultura, roots"); câmera ao vivo em 320×240
   (ampliar exige mudar o tamanho de quadro no firmware); a 1ª resposta da sessão é lenta (~5 s de foto).
6. **Rastreio do rosto — validar** (§0.10). Repetir o `teste_seguir.py` com o dono de frente para a
   câmera, conferindo o enquadramento nas fotos. Ideia, não testada: o centro 90/90 aponta para cima; para
   quem está sentado em frente, começar com o TILT mais baixo ou varrer até achar um rosto.

---

> O restante deste relatório descreve a montagem **anterior** (Freenove ESP32-S3 CAM + INMP441, nomes
> "Rapaz bonito e inteligente"/"Creatura"). Continua válido para o protocolo USB, medições e histórico.

## 1. Objetivo do projeto (o que o usuário pediu)

1. ESP32-S3 com câmera servindo uma **página web só com a imagem da câmera**. ✅
2. **Detecção de rostos** na placa (IA local). ✅
3. **Reconhecimento facial** de uma pessoa específica (fotos do usuário):
   o cadastrado aparece como **"Rapaz bonito e inteligente"** (caixa verde) e qualquer outra pessoa
   como **"Creatura"** (caixa vermelha). ✅
4. **Robô conversacional**: microfone **INMP441** (ouvidos), **MAX98357A** + alto-falante (boca),
   câmera (olhos), **2 servos** (pescoço) e o **Claude como cérebro**, usando a conta Claude do usuário
   num PC com internet. ✅ **funciona de ponta a ponta** (testado por autoteste acústico, §8)
5. Pedido mais recente: *"chegar num momento aleatório e falar, e ele responde logo em seguida"*,
   com componentes dormindo quando não são necessários e o microfone sempre ligado. ✅ (§3)

Idioma do usuário: português do Brasil. O robô fala pt-BR, em **volume baixo, mas audível** (pedido do usuário).

---

## 2. Estado atual (resumo honesto)

| Parte | Estado |
|---|---|
| Link PC ↔ placa **pelo cabo USB** (2 Mbaud, protocolo binário) | ✅ 0 quadros com erro nos testes |
| Microfone INMP441 | ✅ 16 k amostras/s, ruído ~135 RMS após filtro de 250 Hz (era ~1.200) |
| Alto-falante MAX98357A | ✅ Usuário ouviu o bip; volume 25% (`SPK_VOLUME`) |
| Autoteste acústico (alto-falante → mic) | ✅ Tom de 1 kHz detectado 37,7× acima do resto |
| Conversa completa (voz → Whisper → Claude → voz) | ✅ Autoteste: 5–6 de 6 frases entendidas, resposta em **~8–12 s** |
| Câmera dorme/acorda sob demanda | ✅ Acorda em 0,75 s; foto em 1,6 s se dormindo, 0,27 s se acordada |
| Reconhecimento facial | ✅ (testado ontem: dono 61–68% ao vivo) |
| Imagem da câmera | ⚠️ **Escura** nos testes de hoje: lente tampada ou virada para algo escuro (não é software) |
| Servos | ❌ **Não ligados** (usuário pediu teste sem servos). Código pronto, não validado |
| Wi-Fi | ⚠️ Funciona, mas a rede **Wifi_2Solve** é ruim para a ESP32 (§7.2). Não é mais necessário para o robô |
| **Wi-Fi próprio da placa** (rede aberta "Robo-ESP32") | 🟡 Código pronto e compilado, **não gravado nem testado** (§6.4) |
| Build sem fotos / sem senhas (repo público) | ✅ Compila nos dois casos (imagens cinza / `wifi_redes_exemplo.h`) |
| Disparos falsos do detector de voz | ⚠️ Pendência principal (§9.1) |

**O que está gravado na placa hoje:** o firmware **anterior** ao Wi-Fi próprio, com Wi-Fi só nas
redes conhecidas e senhas no código. Tudo o mais desta lista já está nele.

**Placa atual:** a placa conectada **não é a mesma de ontem** (mesmo modelo). A de hoje tem MAC
`c4:9e:7e:00:48:d8` e apareceu na **COM22** neste PC; a anterior tinha `…47:40` na COM21.

---

## 3. Arquitetura final e quem dorme / quem fica ligado

```
                     cabo USB (CH343, 2 Mbaud, quadros binários)
   PC (ponte/robo.py) ◄──────────────────────────────────────────► ESP32-S3 (cam/)
   ─────────────────                                               ──────────────
   detector de voz (VAD) ◄── 'M' microfone (sempre ligado) ─────── INMP441 + filtro 250 Hz
   ao detectar voz ───────── 'C' "wake 20000" ───────────────────► câmera ACORDA (0,75 s)
   Whisper small (pt)
   foto em paralelo ──────── 'C' "capture" ──────────────────────► 'J' JPEG + 'F' rostos
   Claude (claude -p persistente, conta do usuário)
   voz Maria (Windows) ───── 'B' / 'A' PCM / 'E' ────────────────► amplificador ACORDA, toca, DORME
                                                                   câmera DORME após 20 s sem uso
   Wi-Fi da placa: opcional (só para a página da câmera no navegador)
```

| Componente | Estado normal | Acorda quando | Por quê |
|---|---|---|---|
| **Microfone (I2S0)** | **Sempre ligado** | — | Precisa ouvir a qualquer momento |
| Câmera + IA de rosto | **Dormindo** (`esp_camera_deinit`, sem clock nem DMA) | Voz detectada, `capture`, stream aberto | Libera ~30 KB de RAM interna e CPU/PSRAM; acorda antes de a transcrição terminar |
| Amplificador (I2S1) | **Dormindo** (`i2s_stop`: sem clock, o MAX98357A entra em repouso) | Chega fala do PC | Sem chiado e menos consumo; 80 ms de silêncio ao acordar para não cortar a 1ª sílaba |
| Servos | Parados (sem servos ligados) | Gestos/rastreio | — |
| Wi-Fi | Ligado em segundo plano, **não bloqueia nada** | — | Só serve à página da câmera; pode ser desligado com o comando `wifi 0` |

Medições que embasaram as decisões (ver `ponte/testes/`):

- **O ruído do microfone não vem da câmera nem do Wi-Fi.** A mediana ficou entre 1.056 e 1.329 em todas
  as combinações; os picos eram de **120 Hz e 30 Hz**, zumbido da rede elétrica pela alimentação.
  Solução: passa-altas de 4ª ordem a 250 Hz, que levou o ruído para ~135.
- **Câmera ligada vs dormindo não melhorou o Wi-Fi** (perda de 25–52% nos dois casos): a causa é a rede (§7.2).

---

## 4. Hardware

- **Placa:** ESP32-S3 (QFN56) rev v0.2, 16 MB flash, 8 MB PSRAM OPI. Provavelmente uma
  **Freenove ESP32-S3 WROOM CAM**. USB-serial **CH343** (`VID 1A86 PID 55D3`). Neste PC apareceu na **COM22** (em outra máquina será outra; tudo detecta sozinho).
- **Câmera:** OV5640 (PID 0x5640), pinagem ESP32-S3-EYE: XCLK 15, SIOD 4, SIOC 5,
  D7..D0 = 16,17,18,12,10,8,9,11, VSYNC 6, HREF 7, PCLK 13.
- Pinos proibidos: os da câmera, 35–37 (PSRAM), 19/20 (USB), 43/44 (UART0 = link com o PC),
  0/3/45/46 (strapping), 2 e 48 (LEDs).

### 4.1 Ligações (montadas e funcionando, exceto servos)

| Módulo | Pino | Ligar em |
|---|---|---|
| **INMP441** | VDD / GND / L/R | 3V3 / GND / GND |
| | SCK / WS / SD | **GPIO 41 / 42 / 1** |
| **MAX98357A** | VIN / GND | 5V / GND |
| | BCLK / LRC / DIN | **GPIO 47 / 21 / 14** |
| | GAIN, SD | sem ligação |
| **Servo pan** | sinal | **GPIO 38** |
| **Servo tilt** | sinal | **GPIO 39** |
| Servos | +5 V / GND | **fonte 5 V externa** com GND comum |

Pinos definidos em `cam/src/robo.h`. GPIO 38/39 são do slot SD (não use cartão SD).

---

## 5. Estrutura de pastas

Marcados com 🔒 = **fora do GitHub** (`.gitignore`), só existem na máquina local.

```
CLAUDE.md                     instruções para o Claude Code (lido automaticamente)
instalar.bat                  prepara uma máquina nova (venv, Whisper, verificações) - ver §11
LEIAME.md                     resumo para o usuário
RELATORIO_CONTINUIDADE.md     este arquivo
historico/
  conversa_legivel.md         a conversa inteira de desenvolvimento (sem senhas)
  conversa_completa_*.zip  🔒 transcript bruto exportado (tem e-mails, caminhos, senhas, imagens)
cam/                          firmware (PlatformIO)
  platformio.ini              porta detectada automaticamente; roda scripts/fotos_padrao.py antes do build
  scripts/fotos_padrao.py     cria imagens cinza em data/ se as fotos reais não existirem
  src/main.cpp                câmera (dorme/acorda), IA de rosto, cadastro, HTTP, Wi-Fi + rede própria, comandos USB
  src/wifi_redes_exemplo.h    modelo das redes Wi-Fi
  src/wifi_redes.h         🔒 redes e senhas reais (copiar do exemplo)
  src/robo.h / robo.cpp       microfone (+filtro), alto-falante (+sono), servos, UDP, estatísticas
  src/link.h / link.cpp       link binário USB com o PC
  data/face0..8.bin        🔒 fotos de cadastro (RGB565 BE 320x240) embutidas no firmware
ponte/
  robo.py                     o robô: ouvidos (VAD + Whisper), cérebro (Claude), boca (voz Maria)
  link_usb.py                 cliente do link USB (UsbRobot)
  .venv/                   🔒 Python + faster-whisper, numpy, pyserial (instalar.bat cria)
  modelos/                 🔒 Whisper small e base (baixados sozinhos)
  testes/                     logs dos 3 autotestes (gravações de áudio 🔒)
ferramentas/
  conversa_para_md.py         transcript exportado → Markdown legível, apagando as senhas do wifi_redes.h
  ler_serial.py               logs da placa pelo USB (decodifica os quadros)
  testar_usb.py               teste do link USB: foto, mic, autoteste acústico (bip → mic)
  ruido_mic.py                ruído do mic com câmera/Wi-Fi ligados ou desligados
  medir_rede.py               qualidade do Wi-Fi da placa (ping, perda UDP) por configuração
  testar_placa.py             teste pelo Wi-Fi (UDP/HTTP)
  testar_ponte_pc.py          TTS → Whisper → Claude sem a placa
  converter_fotos.py          fotos → .bin de cadastro
fotos_cadastro/           🔒 as 9 fotos originais
```

---

## 6. Firmware (`cam/`)

### 6.1 Compilar e gravar

```
cd cam
%USERPROFILE%\.platformio\penv\Scripts\pio.exe run -t upload
```

- `espressif32@6.10.0` = **Arduino-ESP32 2.0.17**. Não migrar para o core 3.x (I2S legado, LEDC e esp-dl mudam).
- **Feche o `robo.py` antes de gravar**, porque os dois usam a mesma porta.
- A porta é **detectada automaticamente** (as linhas `upload_port`/`monitor_port` estão comentadas
  no `platformio.ini`). Se houver mais de uma placa, descomente e ajuste.
  ⚠️ Não use `Set-Content` do PowerShell nesse arquivo: ele grava BOM e o PlatformIO para de ler.
- Logs: `ponte\.venv\Scripts\python ferramentas\ler_serial.py 40 --reset`. O monitor serial comum
  **não serve mais**: a UART fala binário a 2 Mbaud.
- O boot leva ~20 s (cadastro dos 18 rostos) até "Pronto! Link USB ativo".

### 6.2 Link USB (`link.h`)

Quadro: `[0xA5][0x5A][tipo][tamanho 2 B LE][dados][xor dos dados]`.

| Direção | Tipo | Conteúdo |
|---|---|---|
| placa → PC | `M` | microfone, PCM16 mono 16 kHz, blocos de 20 ms (só enquanto o PC pede `mic 1`, renovado a cada 1,5 s) |
| placa → PC | `L` | log em texto (todo `LOGF` do firmware) |
| placa → PC | `J` / `F` / `S` | JPEG / JSON de rostos + `speaking` / JSON de estatísticas |
| PC → placa | `B` `A` `E` | início, PCM e fim de uma fala para o alto-falante |
| PC → placa | `C` | comandos: `mic 0/1`, `capture`, `faces`, `stats`, `wake <ms>`, `gesture <sim/nao/curioso/centro>`, `servo <pan> <tilt>`, `track 0/1`, `echo 0/1`, `vision 0/1`, `wifi 0/1` |

`echo 1` = o microfone **não** fica mudo enquanto o alto-falante toca (só para autoteste).

### 6.3 Outros pontos importantes do firmware

- **RAM interna é o recurso crítico** (~300 KB, dividida com Wi-Fi/lwIP). Um DMA de 64 KB no mic deixava
  só 6 KB livres e a rede parava de aceitar conexões. Hoje: DMA mic 6×256, alto-falante 6×256,
  buffers de áudio na **PSRAM** (`StreamBuffer`). Livre: ~73–88 KB com a câmera dormindo, ~38 KB acordada.
- Microfone: 32 bits, escolhe sozinho o canal L/R com sinal, `>>14`, **2 biquads passa-altas de 250 Hz**,
  depois `StreamBuffer` de 2 s → USB (`M`) e/ou UDP.
- Câmera: dorme 20 s após o último uso (`VISION_IDLE_MS`). `/capture` e `capture` esperam 3 quadros
  quando a câmera estava dormindo.
- Reconhecimento: `MATCH_THRESHOLD 0.55`, 18 IDs cadastrados na RAM a cada boot (9 fotos + espelhadas).
- Wi-Fi: `WiFiMulti` com **Wifi_2Solve** e **Ronaldo** (senhas em `cam/src/wifi_redes.h`, fora do GitHub), sem economia de
  energia e com potência máxima. **Não bloqueia o boot.**
- HTTP (porta 80) ainda existe para a página da câmera: `/`, `/faces`, `/capture`, `/servo`, `/gesture`,
  `/wake`, `/config?vision=&xclk=&echo=`, `/stats`; stream MJPEG na porta 81. Áudio por **UDP**
  (mic 82, alto-falante 83) para quem usar `--transporte wifi`.

### 6.4 Wi-Fi próprio da placa (modo reserva) — 🟡 compilado, NÃO gravado/testado

Pedido do usuário: em qualquer lugar (outra rede, sem as redes conhecidas), a página da câmera deve
continuar acessível. Implementado em `main.cpp` (`start_own_ap`, `stop_own_ap`, `loop()`):

- Se a placa ficar **30 s** sem nenhuma rede conhecida (`AP_AFTER_MS`), ela cria a rede **"Robo-ESP32"**,
  **aberta, sem senha** (pedido do usuário: "livre e fácil de entrar"). Página: **http://192.168.4.1/**.
- Modo `WIFI_AP_STA`: a cada **2 min** (`AP_STA_RETRY_MS`) ela ainda procura as redes conhecidas; se
  entrar numa, desliga a rede própria.
- O comando USB `stats` informa `ap`, `ap_rede`, `ap_ip`; o `robo.py` mostra no início como abrir a página.
- Para pôr senha: `AP_PASS` em `main.cpp` (mínimo 8 caracteres).
- **Testar depois de gravar:** sem `wifi_redes.h` (ou longe das redes), esperar ~50 s após o boot,
  conectar o celular em "Robo-ESP32" e abrir `http://192.168.4.1/`. Confirmar também que a busca
  periódica das redes conhecidas não derruba a página por muito tempo.

### 6.5 Segredos e repositório público

- Senhas Wi-Fi: `cam/src/wifi_redes.h` (🔒 `.gitignore`). Sem ele, o build usa `wifi_redes_exemplo.h`
  (sem redes), com um `#warning`, e a placa usa só a rede própria.
- Fotos de rosto: `fotos_cadastro/` e `cam/data/` (🔒). Sem elas, `scripts/fotos_padrao.py` gera imagens
  cinza, o cadastro fica vazio e o firmware trata "0 rostos cadastrados" (todos = "Creatura").
- **Nunca** comitar o `.zip` do transcript bruto nem gravações de áudio.

---

## 7. Problemas encontrados e como foram resolvidos

1. **Erro "recorrente" de conexão ao IP da placa:** o PC estava na rede Wifi_2Solve e a placa no hotspot
   Ronaldo. O Windows bloqueia `netsh wlan connect` sem permissão de Localização.
   A placa passou a usar várias redes (WiFiMulti).
2. **A rede Wifi_2Solve é ruim para a ESP32**, mesmo com sinal de -52 dBm: 25–75% de perda de ping,
   latência de 100 ms a 1 s, enquanto o PC fala com o roteador em 11 ms. Causa provável: **canal 6 de
   2,4 GHz congestionado** (4 redes da 2Solve no mesmo canal); o PC deve estar em 5 GHz, que a ESP32
   não tem. Tentativas: TCP → UDP, retry de envio, Wi-Fi sem economia de energia, câmera dormindo,
   XCLK 10 MHz. Melhorou, mas não resolveu. **Solução definitiva: link pelo cabo USB.**
3. **Falta de RAM interna** travava a rede (ver §6.3).
4. **Deriva DC e zumbido no microfone** (oscilação de ±10.000 e 120 Hz) faziam o detector de voz ver
   "fala" o tempo todo e mandar 15 s de ruído para o Whisper (67 s de processamento). Resolvido com o
   filtro de 250 Hz e o detector com ruído medido e recalibração.
5. **Whisper lento e instável** no i5-1235U (2 núcleos P + 8 E, CPU 68% ocupada por VS Code, Edge e
   OneDrive). Resolvido em parte: prioridade **alta** do processo, 4 threads (12 era pior), temperatura
   fixa, sem timestamps e contexto genérico em pt-BR → **~4–6 s**. Benchmark nas gravações: small é bem
   mais preciso que base ("Olá, Robô" vs "Vamos por tudo bem"); base leva ~2–3 s.
6. **Câmera escura:** a imagem está quase toda preta mesmo após 8 s acordada. Confira fisicamente se há
   algo na frente da lente e a orientação (`ferramentas/exemplo_capture.jpg` é de ontem, quando funcionava).
7. **Local do projeto:** `C:\Users\Henrique\robo_esp32` (caminho curto, **fora do OneDrive**). A pedido
   do usuário, **nada deste projeto deve ficar no OneDrive da TOSOLVE/2Solve**; ele foi retirado de lá em
   2026-11-10 (a pasta "Relatório de estágio" do OneDrive tem outros projetos do usuário, que não fazem
   parte deste). O venv foi recriado aqui e funciona. `vad_filter` do Whisper continua desligado
   (onnxruntime não foi testado).

---

## 8. Resultados dos autotestes de conversa (`ponte/testes/autoteste*.log`)

Método: com o microfone ao lado do alto-falante, `robo.py --autoteste "f1|f2|..."` toca cada frase
com a voz Maria **pelo alto-falante da placa** (como se fosse uma pessoa), e o robô ouve, transcreve,
pergunta ao Claude e responde em voz.

| Rodada | Ouviu certo | Tempo fim da fala → resposta | Observação |
|---|---|---|---|
| 1 | 2 de 4 + 1 parcial | 8,9–10,9 s | início cortado; 1 frase não detectada |
| 2 (pré-roll 500 ms, amplificador aquecendo) | **6 de 6** (2 com erro leve) | 10–27 s | Whisper lento (12 threads) |
| 3 (Whisper ajustado, frases novas) | 5 de 6 | **7,6–12 s** | disparos falsos: o robô ouviu e respondeu a própria voz (§9.1) |

Exemplo real: "Qual é a capital do Brasil?" → *"A capital do Brasil é Brasília, Rapaz bonito e
inteligente…"* + gesto "sim". Tempo típico: **~5 s ouvir + ~3,5 s pensar (Haiku) ≈ 8–9 s**.

---

## 9. Pendências (em ordem de prioridade)

### 9.1 Disparos falsos do detector de voz (o robô ouvindo a si mesmo)
No autoteste 3, as frases sem sentido do final ("A gente pode não quantificar o que a gente processa",
"A automática é expurviada"…) eram **o robô ouvindo a própria voz e respondendo**: o usuário confirmou
que ninguém falou. Motivo: no autoteste a placa fica com `echo 1` (mic não fica mudo enquanto o
alto-falante toca), e o mic estava colado no alto-falante; o fim da fala e o eco do ambiente passavam do
mudo de 0,4 s do PC. No uso normal (`echo 0`) a placa também deixa o mic mudo durante a fala + 0,3 s, o
que diminui o problema, mas com mic e alto-falante muito próximos ele ainda pode ocorrer. Esses trechos
viram "" ou frases sem sentido no Whisper e ocupam ~5 s cada, atrasando a próxima fala real.
O usuário pediu para **não corrigir agora** (foi causado pela posição do mic). Quando for tratar:
- afastar o microfone do alto-falante (ou virá-los em direções opostas);
- aumentar o tempo de mudo após o robô falar (hoje 0,4 s no PC + 0,3 s na placa) para ~1 s;
- descartar trechos com menos de ~0,8 s de voz efetiva;
- reativar o VAD Silero do faster-whisper (`pip install onnxruntime`, `vad_filter=True`);
- **palavra de ativação** ("Robô, …") ou responder só quando o rosto do dono estiver na câmera;
- descartar transcrições com `avg_logprob` baixo (já existe o filtro; dá para endurecer).

### 9.2 Câmera escura
Ver §7.6. Depois de resolver, testar "o que você está vendo?" com uma pessoa na frente.

### 9.3 Servos
Ligar os servos (fonte 5 V externa), testar `gesture`, `servo`, rastreio e sinais `PAN_DIR`/`TILT_DIR`.

### 9.4 Latência
Hoje ~8–12 s. Próximos passos: começar a transcrever enquanto a pessoa ainda fala (streaming), sintetizar
e tocar a 1ª frase da resposta enquanto o resto é gerado, `--whisper base` se a precisão bastar, e
reiniciar o processo do Claude a cada N turnos (o contexto cresce indefinidamente).

### 9.5 Reconhecimento ao vivo
Testar com outra pessoa (deve ser "Creatura") e ajustar `MATCH_THRESHOLD`.

---

## 10. Como rodar

```
cd ponte
.venv\Scripts\python robo.py                     # conversa por voz, pelo cabo USB (padrão)
.venv\Scripts\python robo.py --logs-placa        # mostra também os logs da placa
.venv\Scripts\python robo.py --texto             # digitar em vez de falar
.venv\Scripts\python robo.py --modelo sonnet     # mais esperto, mais lento
.venv\Scripts\python robo.py --whisper base      # transcrição mais rápida, menos precisa
.venv\Scripts\python robo.py --salvar-audio      # grava as falas ouvidas em ponte/gravacoes/
.venv\Scripts\python robo.py --autoteste "Oi robô|Que horas são?"   # robô testa a si mesmo
.venv\Scripts\python robo.py --transporte wifi --ip 192.168.15.137  # pelo Wi-Fi (não recomendado)
```

Para recriar o ambiente Python, se a pasta for movida de novo:

```
cd ponte
rmdir /s /q .venv
python -m venv .venv
.venv\Scripts\python -m pip install faster-whisper numpy pyserial
```

Página da câmera (opcional): na rede conhecida, o IP aparece no `robo.py` ao iniciar (no escritório foi
`http://192.168.15.137/`). Em qualquer outro lugar: rede aberta **"Robo-ESP32"** → `http://192.168.4.1/` (§6.4).

---

## 11. Levar para outra máquina

O projeto vai continuar numa **outra máquina** (VS Code + Claude Code), pelo GitHub:

```
git clone https://github.com/popliosemigod/Mini_Jaspy.git C:\Mini_Jaspy
```

- O repositório é **público**: senhas, fotos de rosto, transcript bruto e áudios ficam fora (§6.5).
  Se precisar deles, leve por um meio pessoal. **Não use o OneDrive da TOSOLVE/2Solve** (pedido do usuário).
- Clone num caminho **curto, sem acentos e fora do OneDrive**: caminhos longos já quebraram bibliotecas
  Python neste projeto.
- Ao terminar mudanças: `git add -A && git commit && git push`; na outra máquina, `git pull`.
  Antes de comitar, confira que nenhuma senha entrou (`git diff --cached | findstr /i senha`).

Pré-requisitos da máquina nova:

| Item | Para quê | Obrigatório? |
|---|---|---|
| **Windows** | a voz usa o System.Speech do Windows | sim (em outro SO, trocar o TTS em `synthesize()`) |
| Voz **Microsoft Maria (pt-BR)** | a fala do robô | sim (Configurações → Hora e idioma → Fala → adicionar Português (Brasil)) |
| **Python 3.11+** no PATH | a ponte | sim (foi testado com 3.14.6) |
| **Claude Code** instalado e logado (`claude` no PATH) | o cérebro (`claude -p`) | sim |
| Driver **CH343** (USB-serial da placa) | enxergar a placa | normalmente o Windows instala sozinho |
| **PlatformIO** (extensão do VS Code) | só para **regravar** o firmware | só se for mexer no firmware |
| Internet | Claude + 1º download do Whisper (~480 MB) | sim |

Passo a passo:

1. Clonar o repositório e ligar a placa no USB.
2. Rodar **`instalar.bat`** (cria `ponte\.venv`, instala faster-whisper/numpy/pyserial, baixa o Whisper
   small e verifica Claude, voz Maria, PlatformIO e a porta da placa).
3. Abrir a **pasta raiz** no VS Code e, no Claude Code, mandar: *"Leia o RELATORIO_CONTINUIDADE.md e o
   CLAUDE.md, me resuma o estado do projeto e as pendências."*
4. Testar: `ponte\.venv\Scripts\python ponte\robo.py`.

A placa já está gravada com um firmware que **funciona para conversar**, mas **sem** o Wi-Fi próprio
(§6.4): grave de novo para tê-lo. A porta COM vai ser outra na máquina nova: o `robo.py` acha a placa sozinho (pelo CH343), e o `platformio.ini` está sem
porta fixa (detecção automática). A primeira compilação na máquina nova baixa o toolchain ESP32
(~1 GB) e leva alguns minutos.

## 12. Cadastro facial com outras fotos

1. Fotos `.jpeg` em `fotos_cadastro/`.
2. `python ferramentas/converter_fotos.py fotos_cadastro cam/data` (Python do sistema, que tem Pillow).
3. Se mudar a quantidade: ajustar `board_build.embed_files` (`platformio.ini`) e `FACE_SYM`/`ENROLL_PHOTOS`/`N_TEST` (`main.cpp`).
4. Gravar e conferir nos logs: "foto N: OK / espelhada: OK".
