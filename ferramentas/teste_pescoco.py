"""Teste oficial do pescoco, com o firmware do Jaspy: o Jaspy anuncia cada movimento e o faz devagar.

Uso (feche o robo.py antes):
    ponte\\.venv\\Scripts\\python ferramentas\\teste_pescoco.py              # camera dormindo
    ponte\\.venv\\Scripts\\python ferramentas\\teste_pescoco.py --camera     # camera ligada, como na conversa
    ponte\\.venv\\Scripts\\python ferramentas\\teste_pescoco.py --so-medir   # so mede o relogio, NAO mexe

    ponte\\.venv\\Scripts\\python ferramentas\\teste_pescoco.py --camera --fotos C:\\pasta\\fora\\do\\repo
        # uma foto da camera da cabeca em cada posicao: se o pescoco mexeu, a cena muda

Guarda (09/12/2026): antes de mexer, confere no 'stats' o relogio REAL dos servos (servo_hz, lido dos
registradores). No S3 todos os timers do LEDC dividem um relogio global; se algo o trocasse, o pulso dos
servos mudaria e o pescoco sairia da faixa segura. Suspeitei da camera; a medicao mostrou que nao (ela nem
usa o LEDC), mas a guarda fica: fora de 45..55 Hz o pescoco NAO e movido. Os limites 50..130 continuam
impostos no firmware (servo_write)."""
import os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ponte"))
from link_usb import UsbRobot  # noqa: E402

CAMERA = "--camera" in sys.argv
SO_MEDIR = "--so-medir" in sys.argv
# --fotos DIR (com --camera): uma foto da camera da cabeca em cada posicao - se o pescoco mexeu, a cena
# muda. Use uma pasta FORA do repositorio (as fotos mostram o comodo e as pessoas; o repo e publico).
FOTOS = sys.argv[sys.argv.index("--fotos") + 1] if "--fotos" in sys.argv else None
n_foto = 0

r = UsbRobot()


def espera_placa(prazo=45):
    """A placa leva ~20 s para bootar (cadastro dos rostos): espera o 'stats' responder."""
    t0 = time.time()
    while time.time() - t0 < prazo:
        s = r.stats(2)
        if s:
            return s
    return None


def relogio(rotulo):
    s = r.stats(2) or {}
    hz, xclk = s.get("servo_hz"), s.get("xclk_hz")
    mhz = f"{xclk / 1e6:g}" if xclk else xclk
    sel = {1: "APB 80 MHz", 2: "RC rapido", 3: "XTAL 40 MHz", 0: "nenhum"}.get(s.get("ledc_sel"), s.get("ledc_sel"))
    print(f"{time.strftime('%X')}  [{rotulo}] camera={s.get('camera')}  servos {hz} Hz (previsto 50)  "
          f"timer 0 do LEDC {mhz} MHz (0 = a camera nao usa o LEDC)  relogio global do LEDC: {sel}", flush=True)
    return hz


def liga_camera():
    r.cmd("vision 1")
    t0 = time.time()
    while time.time() - t0 < 15 and not (r.stats(2) or {}).get("camera"):
        time.sleep(0.5)
    time.sleep(1)


def fala(t):
    try:
        import voz
        pcm, _ = voz.synthesize(t)
        r.play(pcm)
        time.sleep(len(pcm) / 32000 + 0.5)
    except Exception as e:   # sem internet a voz falha; o teste continua, mudo
        print("  (sem voz:", str(e)[:60] + ")", flush=True)


def vai(pan, tilt, frase):
    fala(frase)
    r.look(pan, tilt)
    t0 = time.time()
    while time.time() - t0 < 9:
        time.sleep(1)
        s = r.stats(1) or {}
        if abs(s.get("pan", -99) - pan) <= 1 and abs(s.get("tilt", -99) - tilt) <= 1:
            break
    s = r.stats(1) or {}
    foto = ""
    if FOTOS and CAMERA:
        global n_foto
        n_foto += 1
        time.sleep(0.5)   # cabeca parada antes da foto
        jpg = r.capture(5)
        if jpg:
            os.makedirs(FOTOS, exist_ok=True)
            foto = os.path.join(FOTOS, f"{n_foto:02d}_pan{pan}_tilt{tilt}.jpg")
            with open(foto, "wb") as f:
                f.write(jpg)
            foto = "  foto " + os.path.basename(foto)
        else:
            foto = "  (foto falhou)"
    print(f"{time.strftime('%X')}  {frase:<32} -> angulo pan {s.get('pan')} tilt {s.get('tilt')}  "
          f"servos {s.get('servo_hz')} Hz{foto}", flush=True)
    time.sleep(1)


s = espera_placa()
if s is None:
    sys.exit("placa nao respondeu em 45 s")
print(f"placa no ar ha {s.get('uptime_s')} s", flush=True)

try:
    hz = relogio("camera dormindo")
    if CAMERA or SO_MEDIR:
        liga_camera()
        hz = relogio("camera ligada")
    if SO_MEDIR:
        sys.exit(0)
    if hz is None:
        sys.exit("firmware sem 'servo_hz' (antigo): grave o atual antes (ferramentas\\gravar_auto.py)")
    if not 45 <= hz <= 55:
        sys.exit(f"RELOGIO DOS SERVOS ERRADO ({hz} Hz, previsto 50): o pescoco NAO sera movido.")
    vai(90, 90, "Mestre, cabeca no centro.")
    vai(50, 90, "Agora girando para um lado.")
    vai(130, 90, "Agora para o outro lado.")
    vai(90, 90, "Centro de novo.")
    vai(90, 60, "Agora inclinando.")
    vai(90, 120, "Agora para o outro sentido.")
    vai(90, 90, "Pronto, Mestre. Centro.")
    relogio("fim")
finally:
    if CAMERA or SO_MEDIR:
        r.cmd("vision 0")
        time.sleep(0.3)
