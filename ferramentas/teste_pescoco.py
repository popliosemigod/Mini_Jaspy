"""Teste do pescoco com aviso falado: o Jaspy anuncia cada movimento e o faz devagar (10 graus/s).
Uso: ponte\\.venv\\Scripts\\python ferramentas\\teste_pescoco.py   (feche o robo.py antes)
Serve para conferir no olho: os servos mexem? para que lado? (PAN_DIR / TILT_DIR em cam/src/robo.h)
Os limites 50..130 continuam valendo: sao impostos no firmware (servo_write)."""
import os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ponte"))
import voz  # noqa: E402
from link_usb import UsbRobot  # noqa: E402

r = UsbRobot()
time.sleep(0.5)
if r.stats(3) is None:
    sys.exit("placa nao respondeu")


def fala(t):
    pcm, _ = voz.synthesize(t)
    r.play(pcm)
    time.sleep(len(pcm) / 32000 + 0.5)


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
    print(f"{time.strftime('%X')}  {frase:<32} -> PWM pan {s.get('pan')} tilt {s.get('tilt')}", flush=True)
    time.sleep(1)


vai(90, 90, "Mestre, cabeca no centro.")
vai(50, 90, "Agora girando para um lado.")
vai(130, 90, "Agora para o outro lado.")
vai(90, 90, "Centro de novo.")
vai(90, 60, "Agora inclinando.")
vai(90, 120, "Agora para o outro sentido.")
vai(90, 90, "Pronto, Mestre. Centro.")
