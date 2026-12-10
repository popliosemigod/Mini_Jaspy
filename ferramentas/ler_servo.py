"""Le o que o firmware de teste do pescoco (ferramentas/servo_xiao) imprime: angulo e pulso medido no pino.
Uso: ponte\\.venv\\Scripts\\python ferramentas\\ler_servo.py [segundos] [comando]
     comando opcional: c = centro e para (multimetro), s = volta a varrer."""
import sys, time

import serial
import serial.tools.list_ports as lp

seg = float(sys.argv[1]) if len(sys.argv) > 1 else 30
cmd = sys.argv[2] if len(sys.argv) > 2 else ""
portas = [p.device for p in lp.comports() if p.vid == 0x303A]
if not portas:
    sys.exit("XIAO nao encontrada no USB")
s = serial.Serial(portas[0], 115200, timeout=0.3)
s.dtr = True
if cmd:
    s.write(cmd.encode())
t0 = time.time()
while time.time() - t0 < seg:
    linha = s.readline().decode(errors="replace").rstrip()
    if linha:
        print(time.strftime("%X"), linha, flush=True)
s.close()
