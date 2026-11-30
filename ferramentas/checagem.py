"""Checagem rapida da placa pelo cabo (1 minuto): link, microfone, camera, alto-falante e pescoco.
Uso: ponte\\.venv\\Scripts\\python ferramentas\\checagem.py
Feche o robo.py antes: so um programa pode usar a porta por vez.
O alto-falante e medido pelo proprio microfone da placa (modo eco): bipe audivel da' nivel na casa dos mil."""
import os, sys, time, threading

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ponte"))
from link_usb import UsbRobot  # noqa: E402

ok_geral = True


def item(nome, ok, detalhe):
    global ok_geral
    ok_geral &= bool(ok)
    print(f"  [{'OK ' if ok else 'FALHA'}] {nome:<14} {detalhe}", flush=True)


r = UsbRobot()
print(f"Placa em {r.port}")
for _ in range(40):                       # placa recem-ligada leva ~20 s no boot
    st = r.stats(1)
    if st:
        break
    time.sleep(1)
item("link", st is not None, f"uptime {st['uptime_s']} s, volume {st['volume']}%" if st else "sem resposta")
if st is None:
    sys.exit(1)

oks = sum(1 for _ in range(10) if r.stats(1))
item("comandos", oks == 10, f"{oks}/10 respostas, {r.bad_frames} quadros estragados")

niveis = []
def ouvir():
    try:
        for ch in r.mic_chunks():
            a = np.frombuffer(ch, dtype=np.int16).astype(np.float32)
            niveis.append((time.time(), float(np.sqrt(np.mean(a * a)))))
    except Exception:
        pass
threading.Thread(target=ouvir, daemon=True).start()
time.sleep(2)
item("microfone", len(niveis) > 50, f"{len(niveis)} blocos em 2 s")

fotos = [r.capture(7) for _ in range(3)]
boas = [f for f in fotos if f and f[:2] == b"\xff\xd8"]
item("camera", len(boas) == 3, f"{len(boas)}/3 fotos ({', '.join(str(len(f) // 1024) + ' KB' for f in boas)})")

def media(t0, t1):
    v = [x for (t, x) in niveis if t0 <= t <= t1]
    return sum(v) / len(v) if v else -1

r.echo(True)
t0 = time.time(); time.sleep(1.0); base = media(t0, time.time())
t = np.arange(16000 * 2) / 16000
bipe = (np.sin(2 * np.pi * 1000 * t) * 0.5 * 32767).astype(np.int16).tobytes()
t0 = time.time(); r.play(bipe); time.sleep(2.4)
som = media(t0 + 0.5, time.time() - 0.3)
r.echo(False)
item("alto-falante", som > max(5 * base, 120),
     f"bipe 1 kHz no volume {st['volume']}%: nivel {som:.0f} (silencio {base:.0f}; amplificador mudo ~ silencio)")

r.look(110, 90); time.sleep(2.5); s1 = r.stats(2) or {}
r.gesture("centro"); time.sleep(2.5); s2 = r.stats(2) or {}
item("pescoco", abs(s1.get("pan", 0) - 110) <= 2 and abs(s2.get("pan", 0) - 90) <= 2, f"pan 90 -> {s1.get('pan')} -> {s2.get('pan')} (PWM)")

r.mic_stop()
print("TUDO OK" if ok_geral else "HA FALHAS - veja acima")
sys.exit(0 if ok_geral else 1)
