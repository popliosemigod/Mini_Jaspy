"""Teste do Jaspy no PC sem a placa: voz neural -> Whisper -> Claude com uma foto.
Uso: ponte\\.venv\\Scripts\\python ferramentas/testar_ponte_pc.py ponte ferramentas/exemplo_capture.jpg"""
import sys, time, numpy as np
sys.path.insert(0, sys.argv[1])
import robo, voz

t = time.time(); pcm, motor = voz.synthesize("Jaspy, o que eu estou usando?", cache=False)
print(f"TTS ({motor}): {len(pcm)/32000:.1f}s de audio em {time.time()-t:.1f}s")
stt = robo.Transcriber("small")
t = time.time(); txt = stt(np.frombuffer(pcm, dtype=np.int16)); print(f"STT ({time.time()-t:.1f}s): {txt!r}")
print("palavra 'Jaspy' ouvida:", robo.tem_wake(txt), "| pedido:", robo.tirar_wake(txt))
jpg = open(sys.argv[2], "rb").read()
brain = robo.Brain("haiku")
faces = {"list": [{"name": "Mestre", "sim": 0.81}]}
for q in [robo.tirar_wake(txt), "faz que sim com a cabeça", "instala uma biblioteca de planilhas para mim"]:
    t = time.time(); r = brain.ask(q, "Mestre", jpg, faces); print(f"CLAUDE ({time.time()-t:.1f}s):", r)
brain.proc.stdin.close()
