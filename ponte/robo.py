"""
Jaspy - ponte PC <-> robo XIAO ESP32-S3 Sense.

  ouvidos : microfone PDM da placa (USB) -> deteccao de voz -> Whisper (local) -> texto
            so responde quando ouve "Jaspy" (ou logo depois de ter falado: janela de conversa)
  pensar  : silencio de 2 s -> a placa faz "Hmmm" na hora (sintetizado nela) enquanto o PC pensa
  olhos   : foto da camera + reconhecimento facial (dono = "Mestre", outros = "Estranho")
  cerebro : respostas locais (hora, data, volume...) -> Claude rapido (haiku) -> Claude Code com
            ferramentas em segundo plano para tarefas abertas (instalar, criar, pesquisar...)
  maos    : o que a placa nao faz, o PC faz: Chrome, YouTube, musica, apresentacao (acoes.py)
  boca    : voz neural natural (ElevenLabs / edge-tts; Maria offline) -> alto-falante da placa (voz.py)
  pescoco : servos pan/tilt, sempre entre 50 e 130 graus (o limite fica no firmware)

Uso:
  .venv\\Scripts\\python robo.py                 # conversa por voz (diga "Jaspy, que horas sao?")
  .venv\\Scripts\\python robo.py --texto         # digita no teclado em vez de falar
  .venv\\Scripts\\python robo.py --silencio 1.2  # responde mais rapido (padrao 2 s de silencio)
"""
import argparse, base64, collections, concurrent.futures, io, json, os, queue, re, socket
import subprocess, sys, tempfile, threading, time, unicodedata, urllib.request, wave

import numpy as np

import voz
from acoes import achar_claude, Agente, Executor, respostas_locais, sem_acento
from apresentador import Apresentador

RATE = 16000
HERE = os.path.dirname(os.path.abspath(__file__))

SYSTEM_PROMPT = """Voce e Jaspy, um pequeno robo de mesa. Corpo: camera (olhos), microfone (ouvidos),
alto-falante (boca) e pescoco com dois servos. Voce roda ligado a um computador e pode mandar o computador
fazer coisas (abrir Chrome, YouTube, musica, pesquisar, apresentar aulas, instalar programas, criar scripts).

JEITO DE FALAR (obrigatorio):
- Portugues rustico, simples e minimalista de robozinho: verbos no infinitivo, frases curtissimas,
  sem cortesia longa. Maximo de 15 palavras na "fala".
- Comece SEMPRE pelo vocativo informado na mensagem ("Mestre" ou "Estranho").
- Exemplos: "Mestre, tocando Bohemian Rhapsody." / "Estranho, estar usando oculos bonito e camisa verde." /
  "Mestre, nao ter internet. Esperar um pouco, vou tentar outra coisa."
- Sem emojis, markdown ou listas: tudo vira voz.

NUNCA diga que nao pode, nao sabe ou nao consegue. Se nao der para responder na hora, use uma acao
(principalmente "tarefa") e diga para esperar: "Mestre, esperar. Vou trabalhar nisso."

A cada mensagem voce recebe o que a pessoa falou (transcrito; pode ter pequenos erros), o vocativo e o
reconhecimento facial; quando a pergunta e sobre o que voce ve, vem tambem uma foto da camera
(quadrado VERDE "Mestre" = seu dono; VERMELHO "Estranho" = desconhecido).

Responda SEMPRE e SOMENTE com um JSON valido, sem nada antes ou depois:
{"fala": "...", "gesto": "nenhum", "olhar": null, "acao": null}
- "gesto": "sim" (acenar), "nao" (balancar), "curioso" (inclinar), "centro" ou "nenhum".
- "olhar": null, ou {"pan": 50-130, "tilt": 50-130} (90/90 = frente). Normalmente null: o pescoco JA SEGUE
  O ROSTO sozinho durante a conversa (firmware). Pedido de "seguir meu rosto" = so responder, sem acao.
- "acao": null ou um destes:
  {"tipo": "musica", "busca": "musica e artista", "onde": "robo"}   toca NO SEU ALTO-FALANTE (padrao). "pausar"
       e "continuar" (acao midia) controlam essa musica. Use "onde": "pc" so se pedirem no computador/YouTube/tela
  {"tipo": "youtube", "busca": "o que procurar"}               abre o primeiro video
  {"tipo": "abrir", "url": "https://..."}                      abre site no Chrome
  {"tipo": "pesquisar", "busca": "..."}                        pesquisa no Google pelo Chrome
  {"tipo": "midia", "comando": "pausar|continuar|proxima|anterior|volume_pc_mais|volume_pc_menos"}
  {"tipo": "volume", "valor": 0-100 | "mais" | "menos"}        volume da sua voz
  {"tipo": "camera"}                                           abre no computador a sua camera ao vivo
  {"tipo": "apresentacao", "tema": "...", "publico": "..."}    cria slides, abre no Chrome e voce explica como professor
  {"tipo": "tarefa", "pedido": "descricao completa do que fazer no computador"}  (lenta: so se nada acima servir)
  Pedido duplo ("parar a musica e pesquisar X"): use a acao da outra parte ("pesquisar"); a musica para sozinha.
       para TUDO que nao couber acima: instalar drivers/bibliotecas, criar arquivos, pesquisar e resumir,
       automatizar algo, aprender uma habilidade nova. O Claude Code executa em segundo plano e avisa no fim.
"""

# frases que o Whisper costuma "inventar" em silencio/ruido
HALLUCINATIONS = ["amara.org", "legendas pela comunidade", "obrigado por assistir", "inscreva-se",
                  "legenda adriana", "sous-titres", "subtitles by"]

# Palavra de ativacao e como o Whisper costuma escrever "Jaspy"
WAKE_RE = re.compile(r"\b(jaspy|jaspi|jaspe|jaspii|jaspie|jasper|jaspa|jespi|jespy|gaspi|gaspy|chaspi|jasbi|"
                     r"jaz ?pi|jas ?pi|jas ?py|dias ?pi|jazz ?pi|jasp)\b[\s,.!?:;-]*")
WHISPER_PROMPT = "Jaspy, que horas são? Jaspy, tocar música. Conversa em português do Brasil com o robô Jaspy."


def tem_wake(texto):
    return bool(WAKE_RE.search(sem_acento(texto)))


def tirar_wake(texto):
    """Remove o 'Jaspy' do comeco/meio da frase (preservando acentos do resto)."""
    t = sem_acento(texto)
    m = WAKE_RE.search(t)
    if not m:
        return texto.strip()
    # sem_acento preserva o tamanho na maioria dos casos; se nao, devolve sem cortar
    return (texto[:m.start()] + texto[m.end():]).strip(" ,.!?") if len(t) == len(texto) else texto.strip()


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# ------------------------------------------------------------------ placa
class Robot:
    def __init__(self, host):
        self.host = host

    def get(self, path, timeout=3):
        with urllib.request.urlopen(f"http://{self.host}{path}", timeout=timeout) as r:
            return r.read()

    def status(self):
        try:
            return json.loads(self.get("/faces"))
        except Exception:
            return None

    def capture(self):
        try:
            return self.get("/capture", timeout=5)
        except Exception as e:
            log("[olhos] sem foto:", e)
            return None

    def gesture(self, g):
        try: self.get(f"/gesture?g={g}")
        except Exception: pass

    def look(self, pan, tilt):
        try: self.get(f"/servo?pan={int(pan)}&tilt={int(tilt)}")
        except Exception: pass

    def play(self, pcm: bytes):
        """Envia a fala por UDP (porta 83) em pacotes [seq][20 ms de PCM], num ritmo um pouco mais
        rapido que o tempo real; a placa monta um colchao de 300 ms antes de tocar."""
        PKT = 640
        END = (0xFFFFFFFF).to_bytes(4, "little")
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            t0 = time.time()
            for seq, i in enumerate(range(0, len(pcm), PKT)):
                while seq * 0.02 > (time.time() - t0) * 1.5 + 0.5:  # no maximo 0,5 s adiantado
                    time.sleep(0.005)
                s.sendto(seq.to_bytes(4, "little") + pcm[i:i + PKT], (self.host, 83))
            for _ in range(3):
                s.sendto(END, (self.host, 83))
                time.sleep(0.02)

    def wake(self, ms=20000):
        threading.Thread(target=lambda: self._try(f"/wake?ms={int(ms)}"), daemon=True).start()

    def echo(self, on):
        self._try(f"/config?echo={1 if on else 0}")

    def track(self, on):
        self._try(f"/servo?track={1 if on else 0}")

    def sleep_camera(self):
        pass

    # No transporte Wi-Fi (legado) a placa nao tem estes comandos pela pagina HTTP: use o USB.
    def hmm(self, variante=-1):
        pass

    def hmm_stop(self):
        pass

    def volume(self, pct):
        pass

    def _try(self, path):
        try: self.get(path)
        except Exception: pass

    def mic_chunks(self):
        return MicUDP(self.host).chunks()

    def wait_silence(self, max_wait):
        """Espera a placa terminar de tocar (campo speaking do /faces)."""
        end = time.time() + max_wait
        time.sleep(0.4)
        while time.time() < end:
            st = self.status()
            if st is not None and not st.get("speaking"):
                return
            time.sleep(0.2)


class MicUDP:
    """Recebe o microfone da placa por UDP (porta 82): manda HELLO a cada 1 s e recebe
    pacotes [seq uint32][PCM16]. Pacotes perdidos viram silencio (mantem o tempo do audio)."""

    def __init__(self, host):
        self.host = host
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("", 0))
        self.sock.settimeout(1.0)
        self.received = self.lost = 0

    def chunks(self):
        next_seq, last_hello, silent = None, 0.0, 0
        while True:
            if time.time() - last_hello > 1.0:
                self.sock.sendto(b"HELLO", (self.host, 82))
                last_hello = time.time()
            try:
                d, _ = self.sock.recvfrom(4096)
            except socket.timeout:
                silent += 1
                if silent > 5:
                    raise ConnectionError("a placa nao esta enviando audio")
                continue
            silent = 0
            if len(d) < 6:
                continue
            seq = int.from_bytes(d[:4], "little")
            pcm = d[4:]
            if next_seq is not None and seq < next_seq:
                if next_seq - seq > 100:  # placa reiniciou a contagem
                    next_seq = None
                else:
                    continue  # duplicado/atrasado
            if next_seq is not None and seq > next_seq:
                gap = min(seq - next_seq, 25)
                self.lost += gap
                yield bytes(len(pcm) * gap)
            self.received += 1
            next_seq = seq + 1
            yield pcm


def pc_network_hint():
    """Diz em qual rede Wi-Fi o PC esta (o erro mais comum e o PC voltar sozinho para outra rede)."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-NetConnectionProfile | Select -First 1 -Expand Name)"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        out = ""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80)); me = s.getsockname()[0]
    except Exception:
        me = "?"
    finally:
        s.close()
    return f"O PC esta na rede '{out or '?'}' com IP {me}."


def find_robot(ip=None):
    def ok(h):
        try:
            with urllib.request.urlopen(f"http://{h}/faces", timeout=1.5) as r:
                return "faces" in json.loads(r.read())
        except Exception:
            return False

    if ip:
        return ip if ok(ip) else None
    try:
        h = socket.gethostbyname("jaspy.local")
        if ok(h):
            return h
    except Exception:
        pass
    # varre a rede local /24
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80)); me = s.getsockname()[0]
    except Exception:
        return None
    finally:
        s.close()
    base = me.rsplit(".", 1)[0]
    log(f"Procurando a placa na rede {base}.0/24 ...")

    def probe(i):
        h = f"{base}.{i}"
        try:
            with socket.create_connection((h, 80), timeout=0.4):
                pass
        except Exception:
            return None
        return h if ok(h) else None

    with concurrent.futures.ThreadPoolExecutor(64) as ex:
        for r in ex.map(probe, range(1, 255)):
            if r:
                return r
    return None


# ------------------------------------------------------------------ ouvidos


# ------------------------------------------------------------------ ouvidos
class Ears(threading.Thread):
    """Le o microfone da placa (USB ou UDP) e separa as frases por deteccao de voz.

    - on_speech_start(): a voz comecou (so log; a camera NAO acorda por qualquer som, so com "Jaspy")
    - depois de `early` s de silencio, a frase ja vai sendo transcrita "por garantia" (speculate)
    - depois de `silence` s de silencio (padrao 2 s) a frase fecha e vai para out_q como
      (pcm, instante_do_fim, especulacao). Se a pessoa voltar a falar antes, a especulacao e descartada.
    Enquanto o robo fala/pensa o microfone fica mudo (a placa tambem zera o audio)."""

    FRAME = 480  # 30 ms

    def __init__(self, robot, out_q, silence=2.0, early=0.7, speculate=None, show_level=False, on_speech_start=None):
        super().__init__(daemon=True)
        self.robot, self.out_q, self.show_level = robot, out_q, show_level
        self.silence_frames = max(int(silence / 0.03), 10)
        self.early_frames = min(max(int(early / 0.03), 5), self.silence_frames)
        self.speculate = speculate or (lambda pcm: None)
        self.on_speech_start = on_speech_start or (lambda: None)
        self.muted_until = 0.0
        self._mute_count = 0
        self._lock = threading.Lock()

    @property
    def muted(self):
        return self._mute_count > 0

    def mute(self, on):
        with self._lock:
            self._mute_count = self._mute_count + 1 if on else max(self._mute_count - 1, 0)
            if not on and self._mute_count == 0:
                self.muted_until = time.time() + 0.6   # eco do fim da propria fala

    def run(self):
        while True:
            try:
                log(f"[ouvidos] ouvindo o microfone da placa ({self.robot.host})")
                self._listen(self.robot.mic_chunks())
            except Exception as e:
                log("[ouvidos] reconectando ao microfone:", e)
                time.sleep(2)

    def _listen(self, chunks):
        buf = b""
        calib = []                                  # primeiros ~0,6 s: mede o ruido
        noise = None
        hist = collections.deque(maxlen=200)        # ultimos 6 s de RMS (recalibracao)
        pre = collections.deque(maxlen=17)          # 500 ms antes da fala (nao corta a 1a silaba)
        speech, active, loud, quiet, spec = [], False, 0, 0, None
        last_show = 0
        for data in chunks:
            buf += data
            while len(buf) >= self.FRAME * 2:
                fr = np.frombuffer(buf[: self.FRAME * 2], dtype=np.int16)
                buf = buf[self.FRAME * 2:]
                if self.muted or time.time() < self.muted_until:
                    speech, active, loud, quiet, spec = [], False, 0, 0, None
                    pre.clear()
                    continue
                rms = float(np.std(fr.astype(np.float32)))
                if rms < 1.0:
                    continue  # silencio digital (pacote perdido / mic mudo)
                hist.append(rms)
                if noise is None:
                    calib.append(rms)
                    if len(calib) >= 20:
                        noise = float(np.median(calib))
                        log(f"[ouvidos] ruido de fundo medido: {noise:.0f}")
                    continue
                if self.show_level and time.time() - last_show > 0.25:
                    last_show = time.time()
                    print(f"\r nivel {rms:7.0f}  ruido {noise:6.0f}  {'#' * min(60, int(rms / max(noise, 1) * 5))}     ",
                          end="", flush=True)
                start_thr = max(noise * 2.5, 150)
                stop_thr = max(noise * 1.7, 100)
                if not active:
                    noise = 0.98 * noise + 0.02 * min(rms, start_thr)
                    pre.append(fr)
                    loud = loud + 1 if rms > start_thr else 0
                    if loud >= 3:
                        active, speech, quiet, spec = True, list(pre), 0, None
                        log(f"[ouvidos] voz detectada (nivel {rms:.0f}, ruido {noise:.0f})")
                        try:
                            self.on_speech_start()
                        except Exception:
                            pass
                    continue
                speech.append(fr)
                if rms < stop_thr:
                    quiet += 1
                else:
                    quiet, spec = 0, None          # voltou a falar: especulacao antiga nao vale
                dur = len(speech) * 0.03
                voiced = dur - quiet * 0.03
                if quiet == self.early_frames and spec is None and voiced >= 0.5:
                    spec = self.speculate(np.concatenate(speech))
                if quiet >= self.silence_frames or dur > 15:
                    if dur > 15:
                        noise = max(float(np.percentile(hist, 20)), 50.0)
                        log(f"[ouvidos] recalibrando ruido de fundo: {noise:.0f}")
                    if voiced >= 0.5:
                        pcm = np.concatenate(speech)
                        self.out_q.put((pcm, time.time(), spec or self.speculate(pcm)))
                    active, speech, loud, quiet, spec = False, [], 0, 0, None
                    pre.clear()


class Transcriber:
    def __init__(self, size, threads=4):
        from faster_whisper import WhisperModel
        log(f"[ouvidos] carregando Whisper '{size}' (na primeira vez ele e baixado)...")
        self.model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=threads,
                                  download_root=os.path.join(HERE, "modelos"))
        log(f"[ouvidos] Whisper '{size}' pronto")

    def __call__(self, pcm):
        a = pcm.astype(np.float32) / 32768.0
        peak = float(np.max(np.abs(a))) or 1.0
        a = a * (0.9 / peak)
        segs, _ = self.model.transcribe(a, language="pt", beam_size=1, vad_filter=False, temperature=0.0,
                                        without_timestamps=True, condition_on_previous_text=False,
                                        initial_prompt=WHISPER_PROMPT)
        text = " ".join(s.text.strip() for s in segs if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0).strip()
        if any(h in text.lower() for h in HALLUCINATIONS):
            return ""
        return text


# ------------------------------------------------------------------ cerebro
class Brain:
    RESTART_EVERY = 30   # turnos: o contexto do processo persistente cresce sem parar

    def __init__(self, model):
        self.model = model
        self.proc = None
        self.turns = 0
        self.lock = threading.Lock()

    def _start(self):
        cmd = [achar_claude(), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
               "--tools", "", "--no-session-persistence", "--model", self.model, "--system-prompt", SYSTEM_PROMPT]
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     text=True, encoding="utf-8", cwd=HERE)
        self.turns = 0
        log(f"[cerebro] Claude ({self.model}) iniciado")

    def ask(self, heard, voc, jpeg, faces, extra=""):
        with self.lock:
            if self.proc is None or self.proc.poll() is not None or self.turns >= self.RESTART_EVERY:
                if self.proc and self.proc.poll() is None:
                    self.proc.kill()
                self._start()
            self.turns += 1
            if faces and faces.get("list"):
                who = ", ".join(f"{f['name']} ({round(f['sim'] * 100)}%)" for f in faces["list"])
            else:
                who = "nenhum rosto visivel"
            send_photo = bool(jpeg) and is_visual(heard)
            text = (f'A pessoa disse: "{heard}"\nVocativo: {voc}\nReconhecimento facial agora: {who}.\n'
                    f"Agora: {time.strftime('%A %d/%m/%Y %H:%M')}.{extra}")
            if not send_photo:
                text += "\n(Sem foto nesta mensagem. Nao comente sobre a camera.)"
            content = []
            if send_photo:
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                            "data": base64.b64encode(jpeg).decode()}})
            content.append({"type": "text", "text": text})
            msg = {"type": "user", "message": {"role": "user", "content": content}}
            try:
                self.proc.stdin.write(json.dumps(msg) + "\n")
                self.proc.stdin.flush()
                for line in self.proc.stdout:
                    try:
                        j = json.loads(line)
                    except ValueError:
                        continue
                    if j.get("type") == "result":
                        return parse_reply(j.get("result") or "", voc)
            except Exception as e:
                log("[cerebro] erro:", e)
            self.proc = None  # reinicia na proxima
            return {"fala": f"{voc}, cerebro travar. Repetir, por favor.", "gesto": "nenhum", "olhar": None, "acao": None}


VISUAL_WORDS = ("ve", "vê", "ver", "vendo", "enxerg", "olha", "camera", "câmera", "quem", "rosto", "cara",
                "mostr", "segurando", "na mao", "na mão", "cor", "aqui", "isso", "isto", "foto", "imagem",
                "pareço", "pareco", "estou", "usando", "vestindo", "bonito", "roupa", "camisa", "oculos",
                "óculos", "cabelo", "luz")


VISUAL_RE = re.compile(r"\b(ve|ves|ver|vendo|enxerg\w*|olh\w*|camera|quem|rosto|cara|mostr\w*|segurando|na mao|"
                       r"cor|cores|aqui|isso|isto|foto|imagem|pareco|estou|usando|vestindo|bonito|roupa|camisa|"
                       r"oculos|cabelo|luz)\b")
# pedido para o computador ("procurar no Google a foto de X", "toca Y") nao e pergunta sobre a camera
NAO_VISUAL_RE = re.compile(r"\b(pesquis\w*|procur\w*|busca\w*|google|toca\w*|toque|abr[ea]\w*|youtube|musica|video)\b")


def is_visual(text):
    """Pergunta sobre o que a camera ve? Palavra inteira (antes "ve" casava com "vez"/"verde" e "foto" com
    "procurar a foto de...": tirava foto a toa, +8 s em 02/12/2026)."""
    t = sem_acento(text)
    return bool(VISUAL_RE.search(t)) and not NAO_VISUAL_RE.search(t)


def parse_reply(txt, voc="Mestre"):
    m = re.search(r"\{.*\}", txt, re.S)
    if m:
        try:
            j = json.loads(m.group(0))
            if isinstance(j, dict) and j.get("fala") is not None:
                return j
        except ValueError:
            pass
    # nao veio JSON: fala o texto, mas sem virar discurso
    return {"fala": (txt.strip() or f"{voc}, pensar e nao achar resposta.")[:200], "gesto": "nenhum",
            "olhar": None, "acao": None}


_net = {"ok": True, "t": 0.0}


def internet_ok():
    """Teste rapido (cache de 20 s): o Claude e as vozes neurais precisam de internet."""
    if time.time() - _net["t"] < 20:
        return _net["ok"]
    try:
        socket.create_connection(("api.anthropic.com", 443), timeout=1.5).close()
        _net["ok"] = True
    except OSError:
        _net["ok"] = False
    _net["t"] = time.time()
    return _net["ok"]


# ------------------------------------------------------------------ boca
class Mouth:
    """Uma fala por vez (conversa, aula e avisos do agente disputam o alto-falante)."""

    def __init__(self, robot, ears, on_pc=False, gain=1.0):
        self.robot, self.ears, self.on_pc, self.gain = robot, ears, on_pc, gain
        self.lock = threading.Lock()
        self.last_end = 0.0
        self.musica = None   # MusicaNoRobo (acoes.py): pausa durante a fala e volta depois

    def say(self, text):
        if not text:
            return
        with self.lock:
            try:
                pcm, eng = voz.synthesize(text)
            except Exception as e:
                log("[boca] sem voz:", e)
                return
            if self.gain != 1.0:
                a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) * self.gain
                pcm = np.clip(a, -32768, 32767).astype(np.int16).tobytes()
            dur = len(pcm) / 2 / RATE
            pausou = bool(self.musica and self.musica.pausar())   # aviso no meio da musica: pausa e volta
            if self.ears: self.ears.mute(True)
            try:
                if self.on_pc or self.robot is None:
                    import winsound
                    winsound.PlaySound(voz.to_wav(pcm, os.path.join(tempfile.gettempdir(), "jaspy_fala.wav")),
                                       winsound.SND_FILENAME)
                else:
                    self.robot.play(pcm)
                    self.robot.wait_silence(dur + 3)
            except Exception as e:
                log("[boca] erro ao tocar:", e)
            finally:
                if self.ears: self.ears.mute(False)
                self.last_end = time.time()
                if pausou:
                    self.musica.continuar()


class CameraAoVivo:
    """'Jaspy, abre a camera': pagina local (127.0.0.1:8766) com a camera da placa ao vivo, pelo cabo USB,
    sem Wi-Fi. Cada quadro e um 'capture' (JPEG com os quadrados de rosto, ~5 por segundo). A camera fica
    acordada so enquanto a pagina estiver aberta."""

    PORTA = 8766
    # a imagem e 320x240 (tamanho do reconhecimento de rosto): a pagina amplia para a tela toda
    # (02/12/2026: "estou vendo uma telinha minuscula"); dois cliques = tela cheia
    PAGINA = (b"<!doctype html><meta charset=utf-8><title>Camera do Jaspy</title>"
              b"<style>html,body{margin:0;height:100%;background:#000;overflow:hidden}"
              b"img{width:100vw;height:100vh;object-fit:contain;display:block}</style>"
              b"<img src=/ao-vivo alt='camera do Jaspy' ondblclick='document.documentElement.requestFullscreen()'>")

    def __init__(self, robot):
        self.robot, self.srv = robot, None

    def abrir(self):
        if self.srv is None:
            import http.server
            robot = self.robot

            class H(http.server.BaseHTTPRequestHandler):
                def log_message(self, *a):
                    pass

                def do_GET(self):
                    if self.path != "/ao-vivo":
                        self.send_response(200); self.send_header("Content-Type", "text/html")
                        self.end_headers(); self.wfile.write(CameraAoVivo.PAGINA); return
                    self.send_response(200)
                    self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=quadro")
                    self.end_headers()
                    ultimo_wake = 0
                    try:
                        while True:
                            if time.time() - ultimo_wake > 3:
                                robot.wake(6000); ultimo_wake = time.time()   # acordada enquanto assistem
                            jpg = robot.capture(3)
                            if jpg:
                                self.wfile.write(b"--quadro\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                                 + str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                            time.sleep(0.15)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                        pass   # fecharam a pagina

            self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", self.PORTA), H)
            threading.Thread(target=self.srv.serve_forever, daemon=True).start()
            log(f"[camera] ao vivo em http://127.0.0.1:{self.PORTA}/")
        return f"http://127.0.0.1:{self.PORTA}/"


class Thinking:
    """'Hmmm' enquanto pensa: um na hora do silencio e outros a cada ~5 s se demorar (no maximo 3)."""

    def __init__(self, robot):
        self.robot = robot
        self._stop = threading.Event()

    def start(self):
        self._stop.clear()
        if self.robot:
            self.robot.hmm()
            threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        for _ in range(3):
            if self._stop.wait(5.0):
                return
            self.robot.hmm()

    def stop(self):
        self._stop.set()


# ------------------------------------------------------------------ principal
def look_and_gesture(robot, r):
    g = r.get("gesto") or "nenhum"
    if g != "nenhum":
        robot.gesture(g)
    o = r.get("olhar")
    if isinstance(o, dict) and "pan" in o and "tilt" in o:
        robot.look(o["pan"], o["tilt"])   # a placa limita a 50..130


def autotest_thread(robot, phrases, idle_ev, results):
    """Simula uma pessoa: toca cada frase no alto-falante da placa (o mic ao lado ouve) e espera o robo
    responder. Com eco ligado na placa o mic nao fica mudo enquanto o alto-falante toca."""
    time.sleep(3)
    robot.echo(True)
    for ph in phrases:
        idle_ev.wait(120)
        time.sleep(1.5)
        idle_ev.clear()
        log(f"[autoteste] tocando a frase: \"{ph}\"")
        pcm, _ = voz.synthesize(ph)
        results.append({"frase": ph})
        robot.play(pcm)
        robot.wait_silence(len(pcm) / 2 / RATE + 3)
        if not idle_ev.wait(90):
            log("[autoteste] robo nao respondeu em 90 s")
            idle_ev.set()
    idle_ev.wait(120)
    robot.echo(False)
    log("[autoteste] FIM")
    results.append(None)


def high_priority():
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x80)  # HIGH
    except Exception:
        pass


class Who:
    """Decide o vocativo: "Mestre" se o dono foi reconhecido ha pouco, senao "Estranho"."""

    def __init__(self, memoria_s=60):
        self.memoria_s = memoria_s
        self.master_seen = 0.0

    def update(self, faces):
        for f in (faces or {}).get("list", []) or []:
            if f.get("name") == "Mestre":
                self.master_seen = time.time()

    def vocativo(self, faces):
        self.update(faces)
        return "Mestre" if time.time() - self.master_seen < self.memoria_s else "Estranho"


class Estado:
    """Maquina de estados do Jaspy, pensada para nao sobrecarregar o corpo.

      DORMINDO  so o microfone (prioridade unica: ouvir "Jaspy"). Camera dormindo, pescoco parado e
                solto (sem PWM), amplificador desligado, Wi-Fi desligado. Som sem "Jaspy" = ignorado.
      ATENTO    ouviu "Jaspy": acorda a camera (rosto/vocativo), pescoco passa a seguir o rosto, "Hmmm".
      FALANDO   alto-falante ligado, microfone mudo.
      CONVERSA  janela de alguns segundos para continuar sem repetir "Jaspy". Acabou -> DORMINDO.
    """

    def __init__(self, robot, janela, ocupado=lambda: False):
        self.robot, self.janela, self.ocupado = robot, janela, ocupado
        self.nome = "DORMINDO"
        self.ate = 0.0
        self.lock = threading.Lock()
        threading.Thread(target=self._relogio, daemon=True).start()

    def _ir(self, nome):
        if nome != self.nome:
            log(f"[estado] {self.nome} -> {nome}")
            self.nome = nome

    def acordar(self):
        """Ouviu 'Jaspy': puxa os outros componentes."""
        with self.lock:
            self._ir("ATENTO")
            if self.robot:
                self.robot.wake(8000)      # camera acorda ja (0,75 s), em paralelo com a transcricao
                self.robot.track(True)

    def falando(self):
        with self.lock:
            self._ir("FALANDO")

    def conversa(self):
        with self.lock:
            self._ir("CONVERSA")
            self.ate = time.time() + self.janela
            if self.robot:
                self.robot.wake(int(self.janela * 1000))   # camera fica so durante a janela

    def voz_comecou(self):
        """Comecou a falar dentro da janela: ela fica aberta ate a frase acabar (o Ears corta em 15 s).
        Antes (30/11/2026) a janela fechava no meio da frase e a pergunta sem 'Jaspy' se perdia."""
        with self.lock:
            if self.nome == "CONVERSA" and time.time() < self.ate:
                self.ate = time.time() + 20

    def em_conversa(self):
        return self.nome in ("ATENTO", "FALANDO") or time.time() < self.ate

    def dormir(self):
        with self.lock:
            if self.nome == "DORMINDO":
                return
            self._ir("DORMINDO")
            if self.robot:
                self.robot.track(False)
                self.robot.gesture("centro")   # volta para a frente; o firmware solta o servo em 1,5 s

    def _relogio(self):
        while True:
            time.sleep(0.5)
            if self.nome == "CONVERSA" and time.time() > self.ate and not self.ocupado():
                self.dormir()


def main():
    high_priority()
    ap = argparse.ArgumentParser(description="Jaspy - robo XIAO ESP32-S3 Sense com o Claude como cerebro")
    ap.add_argument("--transporte", default="usb", choices=["usb", "wifi"],
                    help="usb (padrao, cabo USB - recomendado) ou wifi (UDP/HTTP pela rede)")
    ap.add_argument("--porta", help="porta USB da placa (padrao: detecta a XIAO ou o CH343)")
    ap.add_argument("--ip", help="IP da placa (so no transporte wifi; padrao: procura sozinho)")
    ap.add_argument("--modelo", default="haiku", help="modelo das respostas rapidas: haiku (padrao), sonnet, opus")
    ap.add_argument("--modelo-agente", default="sonnet", help="modelo das tarefas em segundo plano")
    ap.add_argument("--whisper", default="small", help="tamanho do Whisper: base, small, medium")
    ap.add_argument("--silencio", type=float, default=2.0, help="segundos de silencio que encerram a frase (padrao 2)")
    ap.add_argument("--sem-palavra", action="store_true", help="responder a tudo, sem precisar dizer 'Jaspy'")
    ap.add_argument("--janela", type=float, default=15.0,
                    help="segundos apos o Jaspy falar em que nao precisa dizer 'Jaspy' de novo")
    ap.add_argument("--texto", action="store_true", help="digitar em vez de falar no microfone")
    ap.add_argument("--falar-no-pc", action="store_true", help="tocar a voz no alto-falante do PC")
    ap.add_argument("--volume", type=float, default=1.0, help="ganho extra no PC (0.1 a 1.0)")
    ap.add_argument("--nivel", action="store_true", help="mostra o nivel do microfone (para calibrar)")
    ap.add_argument("--logs-placa", action="store_true", help="mostra os logs da placa (so USB)")
    ap.add_argument("--salvar-audio", action="store_true", help="salva cada fala ouvida em ponte/gravacoes/")
    ap.add_argument("--autoteste", help="frases separadas por | que o robo toca para si mesmo e responde")
    args = ap.parse_args()

    robot = None
    if args.transporte == "usb":
        try:
            from link_usb import UsbRobot
            robot = UsbRobot(args.porta, on_log=(lambda t: log("[placa]", t)) if args.logs_placa else None)
            st = robot.stats(3)
            for _ in range(22):              # talvez ainda esteja no boot (~20 s): espera antes de reiniciar
                if st is not None:
                    break
                st = robot.stats(1)
            if st is None:
                # entrada da USB travada (visto em 30/11/2026): reinicia pelo cabo e tenta de novo
                robot.reiniciar_placa()
                for _ in range(40):          # o boot (cadastro do rosto) leva ~20 s
                    time.sleep(1)
                    st = robot.stats(1)
                    if st is not None:
                        break
            if st is None:
                log(f"Porta {robot.port} aberta, mas a placa nao respondeu nem depois de reiniciar. "
                    "Ela esta com o firmware do Jaspy? (ferramentas\\gravar_auto.py grava)")
                sys.exit(1)
            robot.echo(False)   # robo.py fechado no meio de uma musica deixa o eco ligado na placa
            motivo = {1: "ligou", 3: "reinicio pelo software/cabo", 4: "PANICO (erro no firmware)",
                      5: "WATCHDOG", 6: "WATCHDOG", 7: "WATCHDOG", 9: "QUEDA DE TENSAO (brownout)"}.get(
                st.get("boot_motivo"), f"codigo {st.get('boot_motivo')}")
            log(f"Placa ligada ha {st.get('uptime_s')} s; ultimo reinicio: {motivo}")
            log(f"Placa '{st.get('placa', '?')}' conectada pelo USB ({robot.port}). "
                f"Volume {st.get('volume', '?')}% (teto {st.get('volume_max', '?')}%).")
            if st.get("wifi"):
                log(f"  Pagina da camera: http://{st.get('ip')}/  (rede '{st.get('rede', '')}')")
            elif st.get("ap"):
                log(f"  Pagina da camera: rede '{st.get('ap_rede')}' -> http://{st.get('ap_ip')}/")
        except SystemExit:
            raise
        except Exception as e:
            log("Nao consegui abrir a placa pelo USB:", e)
            log("  Feche outros programas usando a porta (monitor serial, PlatformIO) ou use --transporte wifi.")
            sys.exit(1)
    else:
        host = find_robot(args.ip)
        robot = Robot(host) if host else None
        if robot:
            log(f"Placa encontrada em http://{host}/")
        else:
            log("Placa NAO encontrada.  " + pc_network_hint())
            if not args.texto:
                sys.exit(1)
            log("Seguindo so com teclado + voz no PC (sem camera).")

    heard_q = queue.Queue()
    estado_ref = []      # o Estado nasce depois dos ouvidos; o Ears o avisa quando alguem comeca a falar
    ears = None
    pool = concurrent.futures.ThreadPoolExecutor(2)
    wake_on = not args.sem_palavra
    if not args.texto:
        stt = Transcriber(args.whisper)
        stt_wake = Transcriber("tiny", threads=2) if wake_on else None   # checagem rapida do "Jaspy"

        def speculate(pcm):
            return {"text": pool.submit(stt, pcm),
                    "wake": pool.submit(lambda: tem_wake(stt_wake(pcm[: RATE * 3]))) if stt_wake else None}

        ears = Ears(robot, heard_q, silence=args.silencio, speculate=speculate, show_level=args.nivel,
                    on_speech_start=lambda: estado_ref and estado_ref[0].voz_comecou())
        ears.start()

    on_pc = args.falar_no_pc or robot is None
    mouth = Mouth(robot, ears, on_pc, args.volume)
    brain = Brain(args.modelo)
    brain._start()
    who = Who()
    think = Thinking(robot if not on_pc else None)
    apresentador = None
    estado = Estado(robot, args.janela, ocupado=lambda: bool(apresentador and apresentador.rodando))
    estado_ref.append(estado)

    def falar(texto):
        estado.falando()
        mouth.say(texto)
        estado.conversa()

    agente = Agente(lambda fala: falar(fala), args.modelo_agente)
    apresentador = Apresentador(falar, args.modelo_agente)
    if robot:
        robot.track(False)   # comeca dormindo: pescoco parado, camera dormindo
    executor = Executor(robot, falar, agente, apresentador)
    executor.ocupado_falando = lambda: mouth.lock.locked()
    if robot is not None and args.transporte == "usb":
        executor.abrir_camera = CameraAoVivo(robot).abrir
    mouth.musica = executor.musica
    musica = executor.musica

    idle_ev = threading.Event(); idle_ev.set()
    auto_results = []
    if args.autoteste and robot and not args.texto:
        threading.Thread(target=autotest_thread, daemon=True,
                         args=(robot, [p.strip() for p in args.autoteste.split("|") if p.strip()],
                               idle_ev, auto_results)).start()

    log("Pronto! " + ("Digite e aperte Enter (Ctrl+C sai)." if args.texto
                      else ("Diga \"Jaspy, ...\" (Ctrl+C sai)." if wake_on else "Pode falar (Ctrl+C sai).")))
    if not args.texto:
        falar("Jaspy pronto.")
    def encerrar(motivo):
        """Sai sem deixar a placa no meio de uma transmissao. Matar o processo com a camera mandando
        imagem pelo cabo travou o USB da placa (02/12/2026, so voltou desplugando)."""
        log(f"[saida] {motivo}: desligando musica, camera e microfone antes de fechar a porta")
        try:
            if musica: musica.parar()
            if robot is not None:
                robot.mic_stop(); robot.echo(False); robot.track(False); robot.sleep_camera()
                if hasattr(robot, "tchau"):
                    robot.tchau()
                time.sleep(0.5)
                if hasattr(robot, "ser"):
                    robot.ser.close()
        except Exception as e:
            log("[saida] erro ao encerrar:", e)
        os._exit(0)

    arquivo_parar = os.path.join(HERE, ".parar")   # quem quiser reiniciar o robo cria este arquivo
    if os.path.exists(arquivo_parar):
        os.remove(arquivo_parar)

    def vigia_parar():
        while not os.path.exists(arquivo_parar):
            time.sleep(0.5)
        os.remove(arquivo_parar)
        encerrar("pedido de parada (ponte/.parar)")
    threading.Thread(target=vigia_parar, daemon=True).start()

    retomar = False
    while True:
        seen = {}
        try:
            if args.texto:
                heard = input("\nvoce> ").strip()
                t_end = time.time()
                woke = True
            else:
                while True:
                    try:
                        pcm, t_end, spec = heard_q.get(timeout=1)
                        break
                    except queue.Empty:
                        if auto_results and auto_results[-1] is None:
                            raise KeyboardInterrupt
                idle_ev.clear()
                # com musica tocando no robo, a janela nao vale: a letra da musica nao e pedido
                in_window = (estado.em_conversa() and not (musica and musica.tocando)) or apresentador.rodando
                # "Jaspy" ouvido? (checagem rapida, ja rodando desde o inicio do silencio)
                woke = (not wake_on) or in_window
                if not woke and spec.get("wake") is not None:
                    try:
                        woke = spec["wake"].result(timeout=1.5)
                    except Exception:
                        woke = False
                if woke:
                    retomar = bool(musica and musica.pausar())   # "Jaspy" no meio da musica: pausa para ouvir
                    estado.acordar()       # camera + pescoco so agora
                    think.start()          # "Hmmm" na placa ja no fim do silencio
                if args.salvar_audio:
                    os.makedirs(os.path.join(HERE, "gravacoes"), exist_ok=True)
                    with wave.open(os.path.join(HERE, "gravacoes", time.strftime("%H%M%S") + ".wav"), "wb") as w:
                        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm.tobytes())
                t = time.time()
                heard = spec["text"].result()
                if args.nivel: print()
                log(f"[ouvidos] ({time.time() - t:.1f}s de espera) \"{heard}\"")
                if heard and not woke and tem_wake(heard):
                    retomar = bool(musica and musica.pausar())
                    woke = True; estado.acordar(); think.start()   # o checador rapido errou, o Whisper grande ouviu
        except (KeyboardInterrupt, EOFError):
            if not auto_results:
                encerrar("Ctrl+C")
            break
        if not heard or not woke:
            if heard:
                log("[ouvidos] sem 'Jaspy': ignorando (camera e servos continuam dormindo)")
            think.stop(); idle_ev.set()
            continue
        pedido = tirar_wake(heard) if wake_on else heard
        # "parar musica e pesquisar X": a musica para de vez, qualquer que seja a acao escolhida
        # (02/12/2026: o Claude escolheu "tarefa" e a musica voltou sozinha depois da resposta)
        if musica and re.search(r"\b(para|parar|pare|desliga|desligar|desligue|chega|tira|tirar)\b.{0,20}"
                                r"\b(musica|som|isso|essa)\b", sem_acento(pedido)):
            musica.parar(); retomar = False
        if args.texto:
            estado.acordar()
        # foto (JPEG) so quando a pergunta e sobre o que ele ve; senao, so o resumo dos rostos (vocativo)
        if robot:
            seen = {"faces": robot.status()}
            if is_visual(pedido):
                seen["jpeg"] = robot.capture()
        voc = who.vocativo(seen.get("faces"))
        t_stt = time.time()
        if not pedido:
            r = {"fala": f"{voc}, sim?", "gesto": "curioso"}          # so chamou "Jaspy"
        else:
            r = respostas_locais(pedido, voc)
            if r is None and not internet_ok():
                r = {"fala": f"{voc}, nao ter internet. Nao poder fazer agora. Esperar um pouco, vou tentar outra coisa.",
                     "gesto": "nao"}
            if r is None:
                r = brain.ask(pedido, voc, seen.get("jpeg"), seen.get("faces"),
                              extra=" (Aula em andamento.)" if apresentador.rodando else "")
        t_brain = time.time()
        think.stop()
        log(f"[cerebro] ({t_brain - t_stt:.1f}s) {json.dumps(r, ensure_ascii=False)}")
        if robot:
            look_and_gesture(robot, r)
        log(f"[tempo] fim da fala -> resposta: {time.time() - t_end:.1f}s "
            f"(ouvir+foto {t_stt - t_end:.1f}s, pensar {t_brain - t_stt:.1f}s)")
        if auto_results and auto_results[-1] is not None:
            auto_results[-1].update(ouviu=heard, resposta=r.get("fala", ""), latencia=round(time.time() - t_end, 1),
                                    foto=bool(seen.get("jpeg")))
        acao = r.get("acao")
        if acao:
            executor.executar(acao, voc)   # Chrome/YouTube abrem enquanto ele fala
        falar(r.get("fala", ""))
        # a musica pausada pelo "Jaspy" volta depois da resposta, a menos que o pedido fosse sobre ela
        sobre_musica = isinstance(acao, dict) and (acao.get("tipo") == "musica" or
                                                   (acao.get("tipo") == "midia" and acao.get("comando") in
                                                    ("pausar", "continuar", "proxima")))
        if retomar and musica and not sobre_musica:
            musica.continuar()
        retomar = False
        idle_ev.set()

    if auto_results:
        log("[autoteste] RESULTADO:")
        for x in auto_results:
            if x:
                log(f"   frase: {x['frase']!r} | ouviu: {x.get('ouviu')!r} | latencia: {x.get('latencia')} s | "
                    f"foto: {x.get('foto')} | resposta: {x.get('resposta')!r}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
