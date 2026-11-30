# Jaspy — visão do produto e prompt mestre para o Claude Code

> Documento de referência do projeto. O `CLAUDE.md` da raiz aponta para cá.
> ✅ = implementado no repositório · 🟡 = implementado, falta testar na placa · 🔜 = próximo passo

---

## 0. Papel do Claude Code neste repositório

Você é o engenheiro do **Jaspy**, um robô assistente de mesa. Evolua o repositório (firmware `cam/` + cérebro `ponte/` + `ferramentas/`) em fatias pequenas e testáveis:

1. Antes de codar, leia `CLAUDE.md`, este documento e `RELATORIO_CONTINUIDADE.md`. **Reaproveite, não reescreva** o que já funciona.
2. Proponha o plano da fatia em até 10 linhas e execute.
3. No fim: rode o que der para testar, atualize `RELATORIO_CONTINUIDADE.md` (estado + pendências).

Idioma: código e identificadores podem ficar como estão (mistura pt/en já existente); falas do robô e docs em **português do Brasil**.

---

## 1. O produto

Jaspy é um robô de mesa que escuta, vê e fala, reconhece quem está falando, responde de forma **curta e rústica** e, quando não sabe fazer algo, **pede um tempo e manda o computador fazer** (Claude Code com ferramentas: instalar bibliotecas e drivers, escrever scripts, abrir Chrome e YouTube, montar apresentações).

Exemplos de uso:

| Fala | Caminho | Resposta |
|---|---|---|
| "Jaspy… que dia é hoje?" | local, instantâneo ✅ | "Mestre, hoje ser segunda-feira, 30 de novembro." |
| "Jaspy… que horas são?" | local, instantâneo ✅ | "Mestre, agora ser 9 horas e 18 minutos." |
| "Jaspy… o que estou usando?" | foto + Claude (haiku) ✅ | "Mestre, estar usando óculos bonito e camisa verde." |
| "Jaspy… tocar música X" | local → YouTube no Chrome ✅ | "Mestre, tocando X." |
| "Jaspy… abrir vídeo X no YouTube" | local → Chrome ✅ | "Mestre, abrindo X no YouTube." |
| "Jaspy… gere uma apresentação sobre X e apresente como professor" | slides gerados + Chrome + narração ✅ | aula slide a slide |
| "Jaspy… instale uma biblioteca de planilhas e crie…" | agente Claude Code em segundo plano ✅ | "Mestre, esperar. Vou trabalhar nisso." … "Mestre, pronto." |
| sem internet | ✅ | "Mestre, não ter internet. Não poder fazer agora. Esperar um pouco, vou tentar outra coisa." |

---

## 2. Hardware

| Componente | Função | Observações |
|---|---|---|
| **Seeed XIAO ESP32-S3 Sense** | câmera (OV2640/OV3660), microfone PDM, controle | 8 MB flash, 8 MB PSRAM, **USB nativa** (sem CH343). Só BLE (sem Bluetooth Clássico/A2DP). |
| 2× servo (pescoço pan/tilt) | olhar para quem fala, "sim" e "não" | **Faixa limitada: 90° ± 40 → 50° a 130°** nos dois eixos |
| MAX98357A (QFN) + alto-falante | voz | GAIN hoje com 100 kΩ para GND = 15 dB (máximo) |
| **2 células 18650 com tensão regulada** | alimentação dos servos (e do amplificador) | GND comum com a XIAO |

### 2.1 Pinagem (XIAO ESP32-S3 Sense) — `cam/src/placa.h`

| Pino XIAO | GPIO | Ligar em |
|---|---|---|
| D0 | 1 | sinal do servo **PAN** (esquerda/direita) |
| D1 | 2 | sinal do servo **TILT** (cima/baixo) |
| D2 | 3 | MAX98357A **SD** (SD_MODE): o firmware desliga o amplificador quando não está falando |
| D8 | 7 | MAX98357A **BCLK** |
| D9 | 8 | MAX98357A **LRC** |
| D10 | 9 | MAX98357A **DIN** |
| 5V ou saída regulada | — | MAX98357A **VIN** (ver 2.3) |
| GND | — | GND do MAX, dos servos e do regulador (terra em estrela) |
| D3, D4/D5, D6/D7 | 4, 5/6, 43/44 | livres (a estrutura não comporta mais componentes) |

Já usados pela placa Sense (não ligar nada): câmera, microfone (41/42), LED/microSD (21). D8–D10 são compartilhados com o slot microSD: **não use cartão SD**.

### 2.2 Servos — limite de 50° a 130°

- O limite fica **no firmware**, na única função que gera o PWM (`servo_write` em `cam/src/robo.cpp`): nenhum comando do PC, gesto, rastreio de rosto ou bug passa dele. Constantes em `cam/src/robo.h` (`PAN_MIN/PAN_MAX/TILT_MIN/TILT_MAX`, `SERVO_CENTER 90`).
- Gestos: **"sim"** = acenar no TILT (±12°), **"não"** = balançar no PAN (±18°), "curioso", "pensando" (inclina enquanto faz "Hmmm"), "centro". A base do gesto é afastada das bordas para o gesto inteiro caber na faixa.
- Velocidade limitada (2°/20 ms no rastreio, 4°/20 ms nos gestos).
- Parado por 1,5 s → o PWM é cortado (servo solto): sem zumbido, menos consumo e menos ruído na alimentação.
- **Antes de prender o pescoço:** grave o firmware com os servos soltos (sem o braço), deixe-os ir para 90° e só então encaixe o braço na posição "olhando para a frente".

### 2.3 Alimentação (2 células reguladas)

- Saída regulada de **5 a 6 V, ≥ 2 A** para os servos; capacitor de **470–1000 µF** junto deles.
- O ideal é o MAX98357A **não** dividir o fio com os servos (picos de corrente viram estalos e chiado). Se for a mesma fonte: ferrite + 100–470 µF + 0,1 µF junto ao VIN do MAX, e fios separados até o regulador.
- **GND comum** entre fonte, servos, MAX e XIAO, de preferência num único ponto (estrela).
- A XIAO pode ser alimentada pela USB-C (que também é o link com o PC) ou pelo 5V da fonte, **nunca pelos dois sem diodo**.

### 2.4 Amplificador — volume seguro e chiado

Ganho pelo pino GAIN do MAX98357A:

| GAIN | Ganho |
|---|---|
| 100 kΩ → GND (**atual**) | 15 dB (máximo) |
| direto no GND | 12 dB |
| **solto (recomendado)** | 9 dB |
| direto no VDD | 6 dB |
| 100 kΩ → VDD | 3 dB |

Feito no firmware ✅ (🟡 testar):
- **SD_MODE controlado pelo D2**: amplificador em shutdown sempre que não está falando → **chiado zero em repouso** (a correção mais importante).
- Volume digital com **teto** (`SPK_VOLUME_MAX`, 60%) e padrão 30%; comando "Jaspy, mais baixo/mais alto/volume 40" nunca passa do teto.
- **Fade-in de 150 ms** em toda fala (sem susto), fade-out de 80 ms quando o "Hmmm" é cortado.
- Sequência sem estalo: clock I2S com zeros → SD_MODE alto → silêncio → fala → zeros → SD_MODE baixo.
- Gate de ruído (amostras muito baixas viram zero) e limitador suave (sem estouro).
- No PC (`voz.py`): corte de graves abaixo de ~180 Hz (alto-falante pequeno só distorce neles) e normalização.

Recomendado no hardware 🔜: **soltar o resistor do GAIN (9 dB)** e, se ainda ficar alto, baixar `SPK_VOLUME_MAX`. Menos ganho analógico = menos chiado amplificado.

---

## 3. Arquitetura: corpo e cérebro

A XIAO **não roda o Claude**. Ela é o corpo; o cérebro é o computador (Windows) com o Claude Code logado.

```
┌──────── CORPO: XIAO ESP32-S3 Sense (cam/) ────────┐   USB-C    ┌──────── CÉREBRO: PC (ponte/) ─────────────┐
│ mic PDM → filtro 250 Hz → 'M' (16 kHz)            │───────────►│ detector de voz (2 s de silêncio)         │
│ "Hmmm" sintetizado na placa (instantâneo)         │◄─ hmm ─────│ Whisper tiny ("Jaspy"?) + small (texto)   │
│ câmera dorme/acorda + rosto (Mestre/Estranho)     │◄─ capture ─│ respostas locais (hora, data, música...)  │
│ servos 50–130°, gestos, segue o rosto             │◄─ gesture ─│ Claude haiku (persona Jaspy, JSON+ação)   │
│ MAX98357A: SD_MODE, fade, teto de volume          │◄─ fala ────│ voz neural (ElevenLabs/edge-tts)          │
└───────────────────────────────────────────────────┘            │ ações: Chrome, YouTube, aula, agente      │
                                                                  │ agente: Claude Code com ferramentas       │
                                                                  └───────────────────────────────────────────┘
```

### 3.1 Sem depender de Wi-Fi fixo

- **Link padrão: cabo USB-C** (protocolo binário de quadros, `cam/src/link.h` ↔ `ponte/link_usb.py`). Nenhuma rede envolvida entre robô e PC. ✅
- O PC precisa de internet (qualquer uma: cabo, Wi-Fi, celular roteando) só para o Claude e a voz neural. Sem internet, o Jaspy avisa e continua respondendo hora/data. ✅
- Wi-Fi da placa é opcional (página da câmera). Sem rede conhecida ela cria a rede aberta **"Jaspy-Robo"** → http://192.168.4.1/. 🟡
- Para levar o Jaspy para longe do PC 🔜: **app companion no celular** por BLE — ver [`docs/APP_COMPANION.md`](APP_COMPANION.md).

### 3.2 Protocolo USB (quadros `[A5][5A][tipo][len LE][dados][xor]`)

PC → placa, comandos `C` novos: `hmm [variante]`, `hmm_stop`, `volume <0-100>`; gesto `pensando`. Demais comandos como antes (`RELATORIO_CONTINUIDADE.md` §6.2). O `stats` agora traz `volume`, `volume_max`, `pan`, `tilt`, `placa`. `track 0/1` liga/desliga o pescoço seguindo o rosto (desligado no boot).

---

## 4. Máquina de estados econômica ✅ (🟡 testar na placa)

Regra de ouro: **a única coisa sempre ligada é o microfone, e a única tarefa dele é ouvir "Jaspy".** O nome é que puxa os outros componentes. Classe `Estado` em `ponte/robo.py`; padrões do firmware em `cam/`.

| Estado | Microfone | Câmera | Pescoço | Amplificador | O que dispara a saída |
|---|---|---|---|---|---|
| **DORMINDO** (padrão) | ligado, só detecta voz | **dormindo** (sem clock nem DMA) | parado no centro, **sem PWM** | **desligado** (SD_MODE) | frase com "Jaspy" |
| **ATENTO** | ligado | acorda (0,75 s) para o rosto/vocativo | segue o rosto | desligado → "Hmmm" | resposta pronta |
| **FALANDO** | **mudo** | ligada | gesto da resposta | ligado com fade-in | fim da fala |
| **CONVERSA** (8 s, `--janela`) | ligado, aceita sem "Jaspy" | ligada só pela janela | segue o rosto | desligado | nova frase → ATENTO; tempo acabou → DORMINDO |

- **Som sem "Jaspy" é ignorado**: não acorda câmera, não mexe servo, não fala. Só o PC transcreve para conferir o nome (Whisper `tiny` nos primeiros 3 s).
- **Câmera**: só acorda depois do "Jaspy"; dorme 8 s após o último uso (`VISION_IDLE_MS`). A **foto** só é enviada ao Claude quando a pergunta é visual ("o que estou usando?"); nas outras, vai só o nome do rosto.
- **Pescoço**: rastreio de rosto desligado no boot e ao voltar a dormir; volta ao centro e o PWM é cortado em 1,5 s. Só se mexe na conversa, no "Hmmm" (inclinação "pensando") e nos gestos de resposta.
- **Wi-Fi da placa desligado no boot** (economia, menos ruído e RAM livre para o BLE do app companion). Liga com o comando `wifi 1` se quiser a página da câmera.
- **Aula** (apresentação) mantém o Jaspy em CONVERSA até acabar.

### 4.1 Ciclo de conversa

```
DORMINDO ──voz──► GRAVANDO ──0,7 s de silêncio──► (já transcreve "por garantia")
GRAVANDO ──2 s de silêncio──► "Jaspy" ouvido? ──sim──► ATENTO + "Hmmm" ──► FALANDO ──► CONVERSA (8 s) ──► DORMINDO
                                    └──não──► ignora e continua DORMINDO
```

- **Enquanto escuta, não fala**; enquanto fala ou faz "Hmmm", o microfone fica mudo (na placa e no PC).
- **2 s de silêncio** encerram a frase (`--silencio`). A transcrição começa com 0,7 s de silêncio, então os 2 s quase não somam ao tempo de resposta.
- **"Hmmm"**: gerado na própria placa (5 variações), com a cabeça inclinada "pensando". Se demorar, outro a cada ~5 s (até 3). Quando a resposta chega, some em 80 ms.

Ganhos futuros 🔜: palavra "Jaspy" detectada **na própria placa** (aí nem o áudio sai dela enquanto dorme — essencial para o app companion, ver `docs/APP_COMPANION.md`), TTS em streaming, Whisper `base`.

---

## 5. Voz ✅

`ponte/voz.py`, configurada em `ponte/.env` (modelo em `ponte/env_exemplo.txt`):
1. **ElevenLabs** (`eleven_flash_v2_5`, saída PCM 16 kHz direto) — a voz neural mais usada em projetos de IA. Precisa de chave. Voz padrão: "Adam" (voz pronta da biblioteca); troque o `ELEVENLABS_VOICE_ID` pela que preferir.
2. **edge-tts** (`pt-BR-AntonioNeural`) — voz neural grátis, reserva automática.
3. **Maria** (Windows, offline) — só sem internet.

Frases curtas ficam em cache (`ponte/cache_voz/`). Não clonar voz de pessoa real sem autorização.

---

## 6. Personalidade ✅

Prompt em `ponte/robo.py` (`SYSTEM_PROMPT`): português rústico de robozinho, verbos no infinitivo, no máximo 15 palavras, sempre começando por **"Mestre"** (dono reconhecido nos últimos 60 s) ou **"Estranho"**. Nunca diz que não pode: tenta, usa uma ação ou manda para o agente e pede para esperar. A resposta é um JSON `{"fala", "gesto", "olhar", "acao"}`.

### 6.1 "Nunca dizer não" com segurança

O agente (`ponte/acoes.py`, classe `Agente`) roda `claude -p` em segundo plano, na pasta `ponte/oficina/` (fora do GitHub), com terminal, edição de arquivos e web. Ele instala o que faltar e guarda ferramentas reutilizáveis em `oficina/ferramentas/` (com índice em `INDICE.md`): é assim que o Jaspy "aprende". Limites: comandos destrutivos bloqueados (`BLOQUEADOS`), sem compras, sem mensagens em nome do usuário, sem senhas; quando precisa do humano, diz exatamente o quê. Recomendado 🔜: rodar o Jaspy num usuário do Windows só para ele.

---

## 7. Visão

- Detecção e reconhecimento na placa (esp-dl), cadastro por fotos embutidas no firmware ✅. Rótulos agora **"Mestre"** (verde) e **"Estranho"** (vermelho).
- "O que estou usando?": foto + Claude ✅.
- 🔜 Cadastro por voz ("Jaspy, lembrar de mim, eu ser Ana") e vários nomes; LGPD: biometria é dado sensível — consentimento, armazenamento só local, comando para esquecer, LED de câmera ativa.

---

## 8. Próximas fatias

1. 🟡 Gravar o firmware na XIAO, testar microfone PDM (ganho `MIC_GAIN`), alto-falante (SD_MODE, chiado em repouso), servos (faixa e sentido `PAN_DIR/TILT_DIR`) e a máquina de estados.
2. 🔜 Soltar o resistor do GAIN e recalibrar `SPK_VOLUME_MAX`.
3. 🔜 TTS em streaming e medição de latência ponta a ponta.
4. 🔜 **App companion no celular** (BLE), em fases — `docs/APP_COMPANION.md`.
5. 🔜 Palavra "Jaspy" detectada na placa.
6. 🔜 Cadastro de rostos por voz/pelo app e vários nomes.

## 9. Critérios de aceite

- [ ] Nunca fala enquanto está ouvindo.
- [ ] Dormindo: câmera desligada, servos sem PWM, amplificador desligado; som sem "Jaspy" não acorda nada.
- [ ] "Hmmm" começa logo após 2 s de silêncio (quando ouviu "Jaspy").
- [ ] "Que horas são?" respondido em < 1 s depois do "hmmm".
- [ ] Servos nunca saem de 50–130°.
- [ ] Volume nunca passa de `SPK_VOLUME_MAX`; sem estalo ao começar/terminar a fala; chiado em repouso inaudível.
- [ ] Reconhece o dono ("Mestre"); desconhecido = "Estranho".
- [ ] Nenhuma resposta do tipo "não posso": tenta, pede espera ou diz o que precisa.
- [ ] Sem internet: avisa e continua com hora/data.
