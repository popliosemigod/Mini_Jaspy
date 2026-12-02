"""Acoes do Jaspy no computador: o que a placa nao faz sozinha, ela manda o PC fazer.

  respostas_locais()  hora, data, volume, pausar musica...: respondidas na hora, sem o Claude
  executar(acao)      Chrome, YouTube, musica, pesquisa, teclas de midia, apresentacao, tarefa
  Agente              tarefas abertas ("instale X", "crie um script que...", "aprenda a fazer Y"):
                      Claude Code em segundo plano, com ferramentas, na pasta ponte/oficina/

Tudo que precisar de pacote Python novo tenta instalar sozinho (pip) antes de desistir.
"""
import datetime, importlib, json, os, re, shutil, subprocess, sys, threading, time, unicodedata, urllib.parse, webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
OFICINA = os.path.join(HERE, "oficina")


def achar_claude():
    """O executavel do Claude Code: no PATH ou, se nao, o da versao mais nova da extensao do VS Code.
    Procura a cada vez: a extensao se atualiza sozinha e apaga a pasta antiga (visto em 11/11/2026)."""
    import glob
    achado = shutil.which("claude")
    if achado:
        return achado
    ext = os.path.join(os.path.expanduser("~"), ".vscode", "extensions")
    candidatos = glob.glob(os.path.join(ext, "anthropic.claude-code-*", "resources", "native-binary", "claude.exe"))

    def versao(p):
        m = re.search(r"claude-code-(\d+(?:\.\d+)*)", p)
        return [int(x) for x in m.group(1).split(".")] if m else [0]
    return max(candidatos, key=versao) if candidatos else "claude"


def log(*a):
    print(time.strftime("%H:%M:%S"), "[acoes]", *a, flush=True)


def sem_acento(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def garantir_pacote(modulo, pip_nome=None):
    """Importa um modulo; se faltar, instala com pip (o Jaspy se atualiza sozinho)."""
    try:
        return importlib.import_module(modulo)
    except ImportError:
        log(f"instalando {pip_nome or modulo} ...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", pip_nome or modulo], check=False)
        importlib.invalidate_caches()
        return importlib.import_module(modulo)


# ------------------------------------------------------------------ respostas locais (instantaneas)
DIAS = ["segunda-feira", "terca-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sabado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]


def respostas_locais(texto, voc, robo_volume=None):
    """Devolve {"fala", "gesto", "acao"} para pedidos simples, ou None (vai para o Claude)."""
    t = sem_acento(texto)
    agora = datetime.datetime.now()
    if re.search(r"\b(que horas|que hora|horas sao|hora e agora)\b", t):
        h, m = agora.hour, agora.minute
        return {"fala": f"{voc}, agora ser {h} {'hora' if h == 1 else 'horas'}"
                        + (f" e {m} {'minuto' if m == 1 else 'minutos'}." if m else " em ponto."), "gesto": "nenhum"}
    if re.search(r"\b(que dia|dia e hoje|data de hoje|que data)\b", t):
        return {"fala": f"{voc}, hoje ser {DIAS[agora.weekday()]}, {agora.day} de {MESES[agora.month - 1]}.",
                "gesto": "nenhum"}
    m = re.search(r"\bvolume (?:para |pra |em |a |no )?(\d{1,3})\b", t)
    if m:
        return {"fala": f"{voc}, volume {m.group(1)}.", "acao": {"tipo": "volume", "valor": int(m.group(1))}}
    # volume nas duas ordens: "fala mais baixo", "abaixa o volume", "aumenta o seu volume" (30/11: so pegava uma)
    if re.search(r"\b(fala|falar|volume|voz|som)\b.*\b(mais baixo|abaixa|diminui|menos)\b|"
                 r"\b(abaixa|abaixe|diminui|diminua)\b.*\b(volume|voz|som)\b|\bmais baixo\b", t):
        return {"fala": f"{voc}, falar mais baixo.", "acao": {"tipo": "volume", "valor": "menos"}}
    if re.search(r"\b(fala|falar|volume|voz|som)\b.*\b(mais alto|aumenta|mais)\b|"
                 r"\b(aumenta|aumente|sobe|suba)\b.*\b(volume|voz|som)\b|\bmais alto\b", t):
        return {"fala": f"{voc}, falar mais alto.", "acao": {"tipo": "volume", "valor": "mais"}}
    if re.search(r"\b(pausa|pausar|para a musica|parar a musica|para o video|parar o video|desliga a musica)\b", t) \
            or re.fullmatch(r"\s*(para|pare|parar|chega|silencio)\s*[.!]?\s*", t):
        return {"fala": f"{voc}, pausado.", "acao": {"tipo": "midia", "comando": "pausar"}}
    if re.search(r"\b(continua|continuar|despausa|volta a tocar)\b", t):
        return {"fala": f"{voc}, continuando.", "acao": {"tipo": "midia", "comando": "continuar"}}
    if re.search(r"\b(proxima musica|proximo video|pula|pular)\b", t):
        return {"fala": f"{voc}, proxima.", "acao": {"tipo": "midia", "comando": "proxima"}}
    limpo = texto.strip(" .!?")
    tl = sem_acento(limpo)
    m = re.match(r"^(?:por favor |tenta |tente |pode |voce pode |quero que (?:voce )?)?"
                 r"(?:toca|tocar|toque|coloca|colocar|coloque|bota|botar|poe|por)"
                 r"(?: a| o| uma| um)?(?: musica| cancao| som)?(?: de| do| da)? (.{2,})$", tl)
    if m and not re.search(r"\b(apresentacao|aula|slide)\b", tl):
        busca = limpo[len(limpo) - len(m.group(1)):] if len(tl) == len(limpo) else m.group(1)
        busca, onde = onde_tocar(busca)
        return {"fala": f"{voc}, tocando {busca}" + (" no computador." if onde == "pc" else "."), "gesto": "sim",
                "acao": {"tipo": "musica", "busca": busca, "onde": onde}}
    m = re.match(r"^(?:abre|abrir|abra)(?: o| um)?(?: video)?(?: de| do| da)? (.+?)(?: no youtube)$", tl)
    if m:
        busca = limpo[m.start(1):m.end(1)] if len(tl) == len(limpo) else m.group(1)
        return {"fala": f"{voc}, abrindo {busca} no YouTube.", "gesto": "sim", "acao": {"tipo": "youtube", "busca": busca}}
    if re.search(r"\b(abr\w*|mostr\w*|ver|liga\w*|tela|imagem)\b.{0,40}\bcamera\b|\bcamera\b.{0,25}\b(computador|tela|pc)\b", t):
        return {"fala": f"{voc}, abrir camera no computador.", "gesto": "sim", "acao": {"tipo": "camera"}}
    if re.search(r"\b(para a apresentacao|parar a apresentacao|chega de aula|encerra a aula)\b", t):
        return {"fala": f"{voc}, aula encerrada.", "acao": {"tipo": "parar_apresentacao"}}
    return None


_ONDE_PC = r"\b(?:no|na|pelo|pela) (?:youtube|pc|computador|chrome|navegador|tela)\b"
_ONDE_ROBO = r"\b(?:no|na|pelo|pela|em) (?:seu|sua|teu|tua)? ?(?:alto[- ]?falante|auto[- ]?falante|caixa|audio|som|voz)\b"


def onde_tocar(busca):
    """Separa o lugar do pedido da busca: 'no YouTube Roots' -> ('Roots', 'pc');
    'Roots no seu alto-falante' -> ('Roots', 'robo'). Sem lugar dito: toca no robo."""
    b = sem_acento(busca)
    onde = "pc" if re.search(_ONDE_PC, b) else "robo"
    for padrao in (_ONDE_PC, _ONDE_ROBO):
        m = re.search(padrao, b)
        while m:
            busca = (busca[:m.start()] + busca[m.end():]).strip(" ,.")
            b = sem_acento(busca)
            m = re.search(padrao, b)
    return re.sub(r"\s{2,}", " ", busca).strip(" ,."), onde


# ------------------------------------------------------------------ musica no alto-falante do robo
class MusicaNoRobo:
    """Toca o audio de um video do YouTube NO ALTO-FALANTE DO JASPY: yt-dlp acha o audio, o ffmpeg
    (imageio-ffmpeg, instalado sozinho) converte para PCM 16 kHz mono e o PC manda pelo cabo, como a voz.

    Enquanto toca, o microfone da placa fica aberto (modo eco) para ouvir "Jaspy, ...": quem chama pausa a
    musica, o Jaspy responde e a musica volta do mesmo ponto (robo.py). pausar()/continuar() guardam o ponto."""

    LEAD = 1.0       # segundos de musica enviados a frente do tempo real (o buffer da placa aguenta 20 s)

    def __init__(self, robo):
        self.robo = robo
        self._parar = threading.Event()
        self._thread = None
        self._proc = None
        self.atual = None        # {"titulo", "url", "headers"} da ultima musica (para continuar)
        self.posicao = 0.0       # segundo da musica em que parou

    @property
    def tocando(self):
        return self._thread is not None and self._thread.is_alive()

    @property
    def pausada(self):
        return self.atual is not None and not self.tocando

    def tocar(self, busca, antes=None):
        """Acha o audio (~2 s) e comeca. 'antes' roda depois de achar e antes de tocar (esperar a fala)."""
        self.pausar()
        ytdlp = garantir_pacote("yt_dlp", "yt-dlp")
        with ytdlp.YoutubeDL({"quiet": True, "format": "bestaudio/best", "noplaylist": True}) as y:
            info = y.extract_info(f"ytsearch1:{busca}", download=False)["entries"][0]
        self.atual = {"titulo": info.get("title", busca), "url": info["url"], "headers": info.get("http_headers") or {}}
        log(f"musica no robo: {self.atual['titulo']}")
        if antes:
            antes()
        self._comecar(0.0)

    def continuar(self):
        if self.pausada:
            log(f"musica no robo: continuando em {self.posicao:.0f}s")
            self._comecar(self.posicao)

    def pausar(self):
        """Para de enviar e esvazia o buffer da placa na hora. Devolve True se estava tocando."""
        if not self.tocando:
            return False
        self._parar.set()
        try:
            self._proc.kill()          # destrava a leitura se a rede estiver lenta
        except Exception:
            pass
        self._thread.join(4)
        return True

    def parar(self):
        self.pausar()
        self.atual = None

    def _comecar(self, desde):
        self._parar.clear()
        self._thread = threading.Thread(target=self._rodar, args=(desde,), daemon=True)
        self._thread.start()

    def _rodar(self, desde):
        ff = garantir_pacote("imageio_ffmpeg", "imageio-ffmpeg").get_ffmpeg_exe()
        cmd = [ff, "-hide_banner", "-loglevel", "error",
               "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5"]
        if self.atual["headers"]:
            cmd += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in self.atual["headers"].items())]
        if desde > 0:
            cmd += ["-ss", f"{desde:.1f}"]
        # graves abaixo de 150 Hz o alto-falante pequeno nao toca (so distorcem). dynaudnorm sobe a musica
        # (o audio do YouTube vem com RMS ~1500 de 32767: baixo demais para o alto-falante pequeno) sem
        # estourar o pico. No comeco pula o silencio de abertura do video (Roots: 10 s mudos, 02/12/2026).
        filtro = "highpass=f=150,dynaudnorm=f=200:g=11:p=0.9:m=20"
        if desde <= 0:
            filtro = "silenceremove=start_periods=1:start_threshold=-45dB," + filtro
        cmd += ["-i", self.atual["url"], "-vn", "-ac", "1", "-ar", "16000",
                "-af", filtro, "-f", "s16le", "-"]
        proc = self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.robo.echo(True)          # microfone aberto durante a musica: da para chamar "Jaspy"
        self.robo.send("B")
        t0, enviado = time.time(), 0.0
        try:
            while not self._parar.is_set():
                bloco = proc.stdout.read(640)          # 20 ms
                if not bloco:
                    if not self._parar.is_set():          # acabou a musica (nao foi pausa)
                        self.atual, self.posicao = None, 0.0
                    break
                while enviado > (time.time() - t0) + self.LEAD and not self._parar.is_set():
                    time.sleep(0.01)
                self.robo.send("A", bloco)
                enviado += len(bloco) / 32000
        finally:
            proc.kill()
            if self._parar.is_set():
                self.posicao = desde + min(enviado, time.time() - t0)
                self.robo.send("B")                    # B esvazia o buffer da placa: silencio na hora
            self.robo.send("E")
            self.robo.echo(False)


# ------------------------------------------------------------------ navegador
def achar_chrome():
    cands = []
    if sys.platform == "win32":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LocalAppData")):
            if base:
                cands.append(os.path.join(base, "Google", "Chrome", "Application", "chrome.exe"))
    elif sys.platform == "darwin":
        cands.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(n)
        if p:
            cands.append(p)
    return next((c for c in cands if c and os.path.exists(c)), None)


def abrir_no_chrome(url, nova_janela=False, janela_cheia=False):
    chrome = achar_chrome()
    if chrome and janela_cheia:   # janela propria, sem abas nem barra, maximizada (camera ao vivo)
        subprocess.Popen([chrome, f"--app={url}", "--start-maximized"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif chrome:
        subprocess.Popen([chrome] + (["--new-window"] if nova_janela else []) + [url],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        webbrowser.open(url)   # sem Chrome: navegador padrao
    log("abrindo", url)


def youtube_primeiro(busca):
    """URL do 1o video do YouTube para a busca (yt-dlp, instalado sozinho se faltar)."""
    try:
        ytdlp = garantir_pacote("yt_dlp", "yt-dlp")
        with ytdlp.YoutubeDL({"quiet": True, "extract_flat": True, "skip_download": True}) as y:
            info = y.extract_info(f"ytsearch1:{busca}", download=False)
        vid = info["entries"][0]["id"]
        return f"https://www.youtube.com/watch?v={vid}"
    except Exception as e:
        log("yt-dlp falhou, abrindo a busca:", e)
        return "https://www.youtube.com/results?search_query=" + urllib.parse.quote(busca)


def tecla_midia(cmd):
    vk = {"pausar": 0xB3, "continuar": 0xB3, "proxima": 0xB0, "anterior": 0xB1,
          "volume_pc_mais": 0xAF, "volume_pc_menos": 0xAE, "mudo_pc": 0xAD}.get(cmd)
    if vk is None:
        return False
    if sys.platform == "win32":
        import ctypes
        u = ctypes.windll.user32
        u.keybd_event(vk, 0, 0, 0); u.keybd_event(vk, 0, 2, 0)
        return True
    if shutil.which("playerctl"):   # Linux
        m = {"pausar": "pause", "continuar": "play", "proxima": "next", "anterior": "previous"}.get(cmd)
        if m:
            subprocess.run(["playerctl", m]); return True
    return False


# ------------------------------------------------------------------ agente (Claude Code com ferramentas)
AGENTE_PROMPT = """Voce e o cerebro de trabalho do Jaspy, um robo de mesa. O usuario pediu algo por voz e o
Jaspy NUNCA responde que nao pode: voce tenta de verdade. Voce roda no computador do usuario, na pasta
"oficina" do projeto, com terminal e acesso a internet.

Como trabalhar:
- Faca a tarefa de ponta a ponta. Se faltar biblioteca, programa ou driver, instale (pip, winget, npm...).
- Ferramentas que voce criar e que servirem de novo: salve em ferramentas/ e anote em ferramentas/INDICE.md
  (nome, para que serve, como chamar). Antes de comecar, leia ferramentas/INDICE.md: talvez ja exista.
- Para abrir algo para o usuario ver, use o Chrome (ou o navegador padrao).
- NAO apague arquivos fora da oficina, NAO formate nada, NAO compre nada, NAO envie mensagens em nome do
  usuario e NAO mexa em senhas. Se a tarefa exigir isso, pare e explique o que o usuario precisa fazer.
- Se precisar de algo do humano (login, senha, cabo, reiniciar), diga exatamente o que e.

A ULTIMA linha da sua resposta deve ser:
FALA: <resumo para o Jaspy falar em voz alta, maximo 20 palavras, portugues rustico de robo, verbos no
infinitivo, comecando por "{voc},">
Exemplo: FALA: {voc}, pronto. Instalar biblioteca e abrir planilha no Chrome.
"""

# comandos que o agente nunca roda sozinho
BLOQUEADOS = ["Bash(rm -rf /:*)", "Bash(rm -rf ~:*)", "Bash(sudo:*)", "Bash(format:*)", "Bash(shutdown:*)", "Bash(git push:*)",
              "Bash(reg delete:*)", "Bash(del /s:*)", "Bash(rmdir /s:*)", "Bash(diskpart:*)", "Bash(cipher /w:*)"]


class Agente:
    """Roda tarefas abertas no Claude Code em segundo plano e avisa quando terminar."""

    def __init__(self, ao_terminar, modelo="sonnet"):
        self.ao_terminar, self.modelo = ao_terminar, modelo
        os.makedirs(os.path.join(OFICINA, "ferramentas"), exist_ok=True)
        idx = os.path.join(OFICINA, "ferramentas", "INDICE.md")
        if not os.path.exists(idx):
            open(idx, "w", encoding="utf-8").write("# Ferramentas que o Jaspy aprendeu\n\n")
        self.ocupado = 0

    def pedir(self, pedido, voc):
        threading.Thread(target=self._rodar, args=(pedido, voc), daemon=True).start()

    def _rodar(self, pedido, voc):
        self.ocupado += 1
        t = time.time()
        log(f"agente comecou: {pedido!r}")
        cmd = [achar_claude(), "-p", pedido, "--output-format", "json", "--model", self.modelo,
               "--permission-mode", "acceptEdits",
               "--allowedTools", "Bash", "Read", "Write", "Edit", "Glob", "Grep", "WebSearch", "WebFetch",
               "--disallowedTools", *BLOQUEADOS,
               "--append-system-prompt", AGENTE_PROMPT.replace("{voc}", voc)]
        if os.environ.get("JASPY_AGENTE_CHROME") == "1":
            cmd.append("--chrome")   # integracao do Claude Code com o Chrome (se a sua versao tiver)
        fala = f"{voc}, nao conseguir terminar. Ver o terminal do computador."
        try:
            r = subprocess.run(cmd, cwd=OFICINA, capture_output=True, text=True, encoding="utf-8",
                               timeout=int(os.environ.get("JASPY_AGENTE_TIMEOUT", "900")))
            res = json.loads(r.stdout or "{}").get("result", "") if r.stdout.strip().startswith("{") else r.stdout
            log(f"agente terminou em {time.time() - t:.0f}s:\n{res[-1500:]}")
            m = re.findall(r"FALA:\s*(.+)", res or "")
            if m:
                fala = m[-1].strip()
            elif res:
                fala = f"{voc}, pronto. " + res.strip().splitlines()[-1][:120]
        except subprocess.TimeoutExpired:
            fala = f"{voc}, tarefa demorar demais. Parar. Tentar de outro jeito depois."
        except FileNotFoundError:
            fala = f"{voc}, nao achar Claude Code no computador. Instalar e fazer login."
        except Exception as e:
            log("agente erro:", e)
        finally:
            self.ocupado -= 1
        self.ao_terminar(fala)


# ------------------------------------------------------------------ despachante
class Executor:
    def __init__(self, robo, falar, agente, apresentador):
        self.robo, self.falar, self.agente, self.apresentador = robo, falar, agente, apresentador
        self.volume = 30
        self.musica = MusicaNoRobo(robo) if robo else None

    def executar(self, acao, voc):
        if not isinstance(acao, dict):
            return
        tipo = (acao.get("tipo") or "").lower()
        try:
            if tipo == "musica":
                busca, onde = onde_tocar(acao.get("busca") or "")
                onde = acao.get("onde") or onde
                if self.musica and onde != "pc":
                    threading.Thread(target=self._tocar_no_robo, args=(busca, voc), daemon=True).start()
                else:
                    abrir_no_chrome(youtube_primeiro(busca))
            elif tipo == "camera":
                url = self.abrir_camera() if getattr(self, "abrir_camera", None) else None
                if not url:
                    raise RuntimeError("camera ao vivo indisponivel (sem placa)")
                abrir_no_chrome(url, janela_cheia=True)
            elif tipo in ("youtube", "video"):
                abrir_no_chrome(youtube_primeiro(onde_tocar(acao.get("busca") or "")[0]))
            elif tipo == "abrir":
                url = acao.get("url") or ""
                abrir_no_chrome(url if re.match(r"^[a-z]+://", url) else "https://" + url)
            elif tipo == "pesquisar":
                abrir_no_chrome("https://www.google.com/search?q=" + urllib.parse.quote(acao.get("busca") or ""))
            elif tipo == "midia" and self.musica and (self.musica.atual or self.musica.tocando) \
                    and acao.get("comando") in ("pausar", "continuar", "proxima"):
                cmd = acao.get("comando")              # musica e do robo: controla ela, nao o PC
                if cmd == "pausar": self.musica.pausar()
                elif cmd == "continuar": self.musica.continuar()
                else: self.musica.parar()
            elif tipo == "midia":
                if not tecla_midia(acao.get("comando", "")):
                    self.agente.pedir(f"Controle a midia do computador: {acao.get('comando')}", voc)
            elif tipo == "volume":
                v = acao.get("valor")
                if v == "mais": self.volume += 10
                elif v == "menos": self.volume -= 10
                elif isinstance(v, (int, float)): self.volume = int(v)
                self.volume = max(5, min(100, self.volume))
                if self.robo: self.robo.volume(self.volume)   # a placa ainda limita ao teto dela
            elif tipo == "apresentacao":
                self.apresentador.iniciar(acao.get("tema") or "", voc, acao.get("publico") or "")
            elif tipo == "parar_apresentacao":
                self.apresentador.parar()
            elif tipo == "tarefa":
                self.agente.pedir(acao.get("pedido") or "", voc)
            elif tipo:
                # acao desconhecida: em vez de dizer "nao posso", manda para o agente tentar
                self.agente.pedir(json.dumps(acao, ensure_ascii=False), voc)
        except Exception as e:
            log(f"acao {tipo} falhou ({e}); passando para o agente")
            self._pedir_agente(acao, e, voc)

    def _tocar_no_robo(self, busca, voc):
        def espera_a_fala():                       # o "Mestre, tocando X" sai antes da musica
            time.sleep(0.3)
            while getattr(self, "ocupado_falando", lambda: False)():
                time.sleep(0.1)
        try:
            self.musica.tocar(busca, antes=espera_a_fala)
        except Exception as e:
            log(f"musica no robo falhou ({e}); abrindo no computador")
            abrir_no_chrome(youtube_primeiro(busca))

    def _pedir_agente(self, acao, e, voc):
        self.agente.pedir(f"Fazer isto no computador: {json.dumps(acao, ensure_ascii=False)}. "
                          f"A tentativa direta falhou com: {e}", voc)
