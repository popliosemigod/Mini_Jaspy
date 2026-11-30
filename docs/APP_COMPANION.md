# Jaspy — app companion no celular (proposta)

> Objetivo: levar o Jaspy para longe da mesa **sem comprar nada**. O celular, que já tem bateria, internet e
> Bluetooth, vira o "cabo" entre o robô e o cérebro — e, se você quiser, um cérebro de reserva.
> Estado: 🔜 proposta para discutir e implementar em fases.

---

## 1. Por que o celular

- A XIAO ESP32-S3 tem **Bluetooth Low Energy (BLE 5)**. Não tem Bluetooth Clássico, então nada de "caixinha de som Bluetooth", mas BLE dá conta de voz comprimida, comandos e fotos pequenas.
- O celular tem 4G/Wi-Fi, microfone e alto-falante melhores, tela e roda o dia todo. Nenhum componente novo dentro da estrutura do robô.

## 2. Dois modos

### Modo Ponte (recomendado — custo zero)

```
Jaspy (XIAO) ──BLE──► Celular (app) ──internet──► PC em casa (ponte/robo.py + Claude Code da sua conta)
```

- O celular **só repassa** os mesmos quadros do cabo USB (microfone, fala, comandos, fotos). Todo o cérebro continua no PC: Whisper, Claude Code com a sua conta, voz, Chrome, YouTube, agente.
- Não muda nada na conta do Claude e não tem custo por uso.
- Requisito: o PC ligado e alcançável pela internet. Jeito simples e gratuito: **Tailscale** (rede privada entre celular e PC, sem abrir porta no roteador).
- O `robo.py` ganha um transporte novo, `--transporte celular`, que recebe os quadros por WebSocket em vez da porta USB. O resto do código não muda.

### Modo Bolso (opcional — PC desligado)

```
Jaspy (XIAO) ──BLE──► Celular (app): reconhecimento de voz do celular + Claude pela API + voz
```

- O app pensa sozinho: transcreve com o reconhecimento de voz do próprio celular (grátis, no aparelho), pergunta ao Claude e fala com a voz neural.
- ⚠️ O Claude Code e o login da sua assinatura **não rodam no celular**. Este modo precisa de uma **chave da API da Anthropic**, cobrada por uso (separada da assinatura). Por isso ele fica **desligado por padrão**: só use se e quando quiser.
- Sem chave, o Modo Bolso ainda faz o básico sem nuvem: hora, data, volume, "não ter internet, esperar" e guarda os pedidos de PC numa fila para quando o PC voltar.
- Ações no próprio celular: abrir YouTube/Spotify/mapas no celular, lembretes.

## 3. O que trafega pelo BLE

Mesmo protocolo de quadros do USB (`[A5][5A][tipo][len][dados][xor]`, `cam/src/link.h`), num serviço GATT "Jaspy":

| Característica | Direção | Conteúdo |
|---|---|---|
| `AUDIO_IN` | placa → celular (notify) | microfone, **IMA-ADPCM 4:1** (16 kHz → 64 kbit/s) |
| `AUDIO_OUT` | celular → placa (write sem resposta) | fala do Jaspy, ADPCM 64 kbit/s |
| `CMD` | celular → placa | comandos de texto (`hmm`, `volume`, `gesture`, `track`, `capture`...) |
| `EVT` | placa → celular (notify) | rostos, estatísticas, logs, JPEG em pedaços |

- Folga: BLE 5 com PHY 2M aguenta algumas centenas de kbit/s na prática; 64 kbit/s em cada sentido sobra.
- Foto QVGA (~10 KB) leva uma fração de segundo. **Música não passa pelo BLE**: toca no próprio celular (soa melhor de qualquer forma).

## 4. Bateria e a máquina de estados (o ponto mais importante)

Mandar o microfone 24 horas pelo BLE gastaria a bateria do robô e do celular. Por isso o app companion depende da máquina de estados econômica (`docs/JASPY.md` §4) e de dois passos no firmware:

1. **Detector de voz na placa**: dormindo, a placa só transmite áudio quando há voz (energia acima do ruído). Silêncio = rádio quieto.
2. **"Jaspy" detectado na própria placa**: um modelo pequeno de palavra de ativação (estilo microWakeWord, treinado com vozes sintéticas dizendo "Jaspy") roda no ESP32-S3. Dormindo, **nenhum áudio sai da placa** até ouvir o nome; aí ela acorda câmera, pescoço e o link.

RAM: o BLE (NimBLE) precisa de ~50–70 KB de RAM interna. Por isso o **Wi-Fi da placa já fica desligado no boot** e a câmera dorme fora da conversa: é o que libera espaço para o BLE conviver com a câmera e o reconhecimento de rosto.

## 5. O app

Funções:
- Procurar e conectar no "Jaspy" (reconecta sozinho).
- Escolher o modo (Ponte / Bolso) e o PC de destino.
- Conversa em texto (histórico do que ele ouviu e respondeu) e botão para falar pelo microfone do celular.
- Volume do Jaspy (respeitando o teto do firmware), servos (centro/gestos), foto da câmera.
- **Cadastrar rosto pela câmera do celular** (hoje o cadastro exige regravar o firmware).

Tecnologia, conforme o celular:
- **Android**: protótipo rápido como **página web com Web Bluetooth** no Chrome (sem instalar nada, publicada como página privada) → depois app nativo (Flutter ou Kotlin) para funcionar com a tela apagada.
- **iPhone**: o Safari não tem Web Bluetooth, então já começa como app nativo (Flutter ou Swift).
- Flutter serve os dois com o mesmo código.

## 6. Fases

| Fase | Onde | Entrega |
|---|---|---|
| 1 | firmware | camada de transporte (USB e BLE com os mesmos quadros); serviço GATT "Jaspy"; USB continua funcionando |
| 2 | ponte | `--transporte celular` (WebSocket) no `robo.py` |
| 3 | app | protótipo: BLE ↔ WebSocket (Modo Ponte), tela de status e conversa |
| 4 | firmware | ADPCM nos dois sentidos + detector de voz na placa |
| 5 | firmware | "Jaspy" detectado na placa |
| 6 | app | Modo Bolso (opcional), cadastro de rosto pelo celular |

Critério de pronto do Modo Ponte: com o robô a 5 m do celular e o PC em outra rede, "Jaspy, que horas são?" responde com o mesmo tempo do cabo USB + no máximo ~0,5 s.
