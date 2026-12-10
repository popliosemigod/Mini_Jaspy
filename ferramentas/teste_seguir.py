"""Teste de rastreio: o Jaspy segue o rosto com a camera da cabeca e os servos do pescoco.

Uso (feche o robo.py antes):
    ponte\\.venv\\Scripts\\python ferramentas\\teste_seguir.py [segundos=75] [--fotos PASTA_FORA_DO_REPO]

O firmware ja segue o rosto quando o rastreio esta ligado ("track 1"; robo_track_face em cam/src/robo.cpp):
rosto fora da zona morta (25 px na horizontal, 20 px na vertical) -> o alvo do pescoco anda 0,04 grau por
pixel de erro, a no maximo 10 graus/s, sempre dentro de 50..130. Este teste liga camera e rastreio, mede a
cada ~0,5 s onde o rosto esta (cx, cy no quadro de 320x240) e o angulo do pescoco, e no fim resume: quanto
tempo teve rosto, quao longe do centro ele ficou, quanto o pescoco andou e se, depois de a cabeca girar, o
rosto chegou mais perto do centro (a prova fisica de que a direcao esta certa).
As fotos (--fotos) mostram o comodo e as pessoas: use uma pasta FORA do repositorio (o repo e publico)."""
import os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ponte"))
from link_usb import UsbRobot  # noqa: E402

argv = sys.argv[1:]
FOTOS = None
if "--fotos" in argv:
    i = argv.index("--fotos")
    FOTOS = argv[i + 1]
    del argv[i:i + 2]
SEG = float(argv[0]) if argv else 75
W, H = 320, 240            # QVGA (cam/src/main.cpp)
ZONA_X, ZONA_Y = 25, 20    # zona morta do robo_track_face

r = UsbRobot()


def espera_placa(prazo=45):
    t0 = time.time()
    while time.time() - t0 < prazo:
        s = r.stats(2)
        if s:
            return s
    return None


def fala(t):
    try:
        import voz
        pcm, _ = voz.synthesize(t)
        r.play(pcm)
        time.sleep(len(pcm) / 32000 + 0.5)
    except Exception as e:   # sem internet a voz falha; o teste continua, mudo
        print("  (sem voz:", str(e)[:60] + ")", flush=True)


s = espera_placa()
if s is None:
    sys.exit("placa nao respondeu em 45 s")
hz = s.get("servo_hz")
if hz is None or not 45 <= hz <= 55:
    sys.exit(f"relogio dos servos {hz} Hz (previsto 50): o pescoco NAO sera movido")

amostras, perdidas, n_foto = [], 0, 0
try:
    r.cmd("vision 1")
    t0 = time.time()
    while time.time() - t0 < 15 and not (r.stats(2) or {}).get("camera"):
        time.sleep(0.5)
    r.look(90, 90)
    fala("Mestre, vou seguir seu rosto. Mexa-se devagar, para os lados, para cima e para baixo.")
    r.track(True)
    print(f"{time.strftime('%X')}  rastreio ligado por {SEG:.0f} s", flush=True)
    t0 = time.time()
    ultimo_print, prox_foto = -9.0, 3.0
    while time.time() - t0 < SEG:
        f = r.status(1.5)
        agora = time.time() - t0
        if not f:
            perdidas += 1
            continue
        cx, cy = f.get("cx", -1), f.get("cy", -1)
        a = (agora, f.get("faces", 0), cx, cy, f.get("pan"), f.get("tilt"))
        amostras.append(a)
        if agora - ultimo_print >= 2:
            ultimo_print = agora
            if cx >= 0:
                nomes = ",".join(x.get("name", "?") for x in f.get("list", []))
                print(f"{agora:5.1f}s  {nomes:<16} erro ({cx - W // 2:+4d},{cy - H // 2:+4d}) px  "
                      f"pan {a[4]} tilt {a[5]}  {f.get('fps')} q/s", flush=True)
            else:
                print(f"{agora:5.1f}s  sem rosto                            pan {a[4]} tilt {a[5]}", flush=True)
        if FOTOS and agora >= prox_foto:
            prox_foto += 10
            jpg = r.capture(4)
            if jpg:
                n_foto += 1
                os.makedirs(FOTOS, exist_ok=True)
                with open(os.path.join(FOTOS, f"seguir_{n_foto:02d}_{int(agora):02d}s.jpg"), "wb") as fh:
                    fh.write(jpg)
        time.sleep(0.35)
finally:
    r.track(False)
    r.look(90, 90)
    r.cmd("vision 0")
    fala("Pronto, Mestre.")

# ---------------- resumo ----------------
com = [a for a in amostras if a[1] > 0 and a[2] >= 0]
print(f"\namostras {len(amostras)} (respostas perdidas no cabo: {perdidas}); com rosto {len(com)} "
      f"({100 * len(com) // max(1, len(amostras))}%)")
if com:
    dx = sorted(abs(a[2] - W / 2) for a in com)
    dy = sorted(abs(a[3] - H / 2) for a in com)
    centr = sum(1 for a in com if abs(a[2] - W / 2) <= ZONA_X and abs(a[3] - H / 2) <= ZONA_Y)
    print(f"distancia do rosto ao centro: mediana {dx[len(dx) // 2]:.0f} px na horizontal, "
          f"{dy[len(dy) // 2]:.0f} px na vertical; dentro da zona morta {100 * centr // len(com)}% do tempo")
pans = [a[4] for a in amostras if a[4] is not None]
tilts = [a[5] for a in amostras if a[5] is not None]
if pans and tilts:
    print(f"o pescoco andou: pan {min(pans)}..{max(pans)}, tilt {min(tilts)}..{max(tilts)}")
# prova fisica da direcao: depois de a cabeca girar, o rosto ficou mais perto do centro?
ap = af = at = aft = 0
for a, b in zip(amostras, amostras[1:]):
    if a[2] < 0 or b[2] < 0 or None in (a[4], b[4], a[5], b[5]):
        continue
    ea, eb = a[2] - W / 2, b[2] - W / 2
    if abs(ea) > ZONA_X and b[4] != a[4]:
        if abs(eb) < abs(ea):
            ap += 1
        else:
            af += 1
    ea, eb = a[3] - H / 2, b[3] - H / 2
    if abs(ea) > ZONA_Y and b[5] != a[5]:
        if abs(eb) < abs(ea):
            at += 1
        else:
            aft += 1
print(f"depois de girar, o rosto chegou mais perto do centro: pan {ap} vezes (afastou {af}); "
      f"tilt {at} vezes (afastou {aft})")
