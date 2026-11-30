"""Jaspy professor: gera uma apresentacao sobre um tema, abre no Chrome e explica slide a slide.

O Claude escreve so o conteudo (JSON com titulo, topicos e a fala de cada slide); o HTML e montado aqui.
Um servidorzinho local (127.0.0.1:8765) serve a pagina e diz qual slide mostrar: o Jaspy fala o slide,
avanca sozinho e a pagina acompanha. Arquivos ficam em ponte/oficina/apresentacoes/<tema>/.
"""
import html, http.server, json, os, re, socketserver, subprocess, threading, time

from acoes import OFICINA, abrir_no_chrome, achar_claude, sem_acento, log

PORTA = 8765
PASTA = os.path.join(OFICINA, "apresentacoes")

PROMPT = """Crie uma aula curta em slides sobre o tema abaixo, para ser apresentada em voz alta por um robo professor.
Tema: {tema}
Publico: {publico}

Responda SOMENTE com um JSON valido, sem nada antes ou depois:
{{"titulo": "...", "slides": [{{"titulo": "...", "topicos": ["...", "..."], "fala": "..."}}]}}
Regras: 5 a 8 slides; 2 a 4 topicos curtos por slide (no maximo 8 palavras cada); "fala" com 2 a 4 frases
claras e didaticas em portugues do Brasil, como um professor simpatico explicando o slide (nao leia os
topicos, explique). O primeiro slide apresenta o tema; o ultimo resume e faz uma pergunta para a turma."""

PAGINA = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>{titulo}</title>
<style>
 html,body{{margin:0;height:100%;background:#0f1420;color:#eef2f8;font-family:Segoe UI,Roboto,Arial,sans-serif}}
 .s{{display:none;height:100vh;box-sizing:border-box;padding:7vh 9vw;flex-direction:column;justify-content:center}}
 .s.on{{display:flex;animation:in .5s ease}}
 @keyframes in{{from{{opacity:0;transform:translateY(16px)}}to{{opacity:1}}}}
 h1{{font-size:5.2vw;margin:0 0 4vh;color:#7cc4ff}} h2{{font-size:3.6vw;margin:0 0 5vh;color:#7cc4ff}}
 li{{font-size:2.5vw;margin:1.6vh 0;line-height:1.3}} ul{{padding-left:3vw}}
 .rod{{position:fixed;bottom:2.5vh;right:3vw;font-size:1.4vw;opacity:.55}}
 .bar{{position:fixed;left:0;bottom:0;height:.8vh;background:#7cc4ff;transition:width .5s}}
</style></head><body>
{slides}
<div class="rod">Jaspy &middot; <span id="n">1</span>/{total}</div><div class="bar" id="bar"></div>
<script>
 const S=[...document.querySelectorAll('.s')];
 function show(i){{S.forEach((s,k)=>s.classList.toggle('on',k===i));document.getElementById('n').textContent=i+1;
   document.getElementById('bar').style.width=((i+1)/S.length*100)+'%';}}
 show(0);let cur=0;
 setInterval(async()=>{{try{{const r=await fetch('/estado?'+Date.now());const j=await r.json();
   if(j.slide!==cur){{cur=j.slide;show(cur);}}}}catch(e){{}}}},300);
 document.addEventListener('dblclick',()=>document.documentElement.requestFullscreen&&document.documentElement.requestFullscreen());
</script></body></html>"""


class _Servidor(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Apresentador:
    def __init__(self, falar, modelo="sonnet"):
        self.falar, self.modelo = falar, modelo   # falar(texto) bloqueia ate terminar de falar
        self.slide = 0
        self.rodando = False
        self._parar = threading.Event()
        os.makedirs(PASTA, exist_ok=True)
        estado = self

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k):
                super().__init__(*a, directory=PASTA, **k)

            def log_message(s, *a):
                pass

            def do_GET(s):
                if s.path.startswith("/estado"):
                    b = json.dumps({"slide": estado.slide}).encode()
                    s.send_response(200); s.send_header("Content-Type", "application/json")
                    s.send_header("Cache-Control", "no-store"); s.end_headers(); s.wfile.write(b)
                else:
                    super().do_GET()

        self.srv = _Servidor(("127.0.0.1", PORTA), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def parar(self):
        self._parar.set()

    def iniciar(self, tema, voc, publico=""):
        if self.rodando:
            self.parar(); time.sleep(0.5)
        threading.Thread(target=self._aula, args=(tema, voc, publico), daemon=True).start()

    def _gerar(self, tema, publico):
        cmd = [achar_claude(), "-p", PROMPT.format(tema=tema, publico=publico or "geral"), "--output-format", "json",
               "--model", self.modelo, "--tools", ""]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=180)
        txt = json.loads(r.stdout).get("result", "")
        m = re.search(r"\{.*\}", txt, re.S)
        return json.loads(m.group(0))

    def _aula(self, tema, voc, publico):
        self.rodando = True
        self._parar.clear()
        try:
            dados = self._gerar(tema, publico)
            slug = re.sub(r"[^a-z0-9]+", "-", sem_acento(dados.get("titulo") or tema)).strip("-")[:50] or "aula"
            d = os.path.join(PASTA, slug)
            os.makedirs(d, exist_ok=True)
            json.dump(dados, open(os.path.join(d, "slides.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            slides = []
            for i, s in enumerate(dados["slides"]):
                tag = "h1" if i == 0 else "h2"
                itens = "".join(f"<li>{html.escape(t)}</li>" for t in s.get("topicos", []))
                slides.append(f'<section class="s"><{tag}>{html.escape(s.get("titulo", ""))}</{tag}><ul>{itens}</ul></section>')
            open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(
                PAGINA.format(titulo=html.escape(dados.get("titulo", tema)), slides="\n".join(slides), total=len(slides)))
            self.slide = 0
            abrir_no_chrome(f"http://127.0.0.1:{PORTA}/{slug}/index.html", nova_janela=True)
            time.sleep(2.5)
            self.falar(f"{voc}, aula pronta. Prestar atencao.")
            for i, s in enumerate(dados["slides"]):
                if self._parar.is_set():
                    break
                self.slide = i
                time.sleep(0.8)
                self.falar(s.get("fala", ""))
                time.sleep(0.6)
            if not self._parar.is_set():
                self.falar(f"{voc}, aula acabar. Perguntar se tiver duvida.")
        except Exception as e:
            log("apresentacao falhou:", e)
            self.falar(f"{voc}, aula dar erro. Tentar de novo.")
        finally:
            self.rodando = False
