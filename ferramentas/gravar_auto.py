"""Grava a XIAO sozinho, sem apertar botao.

    python ferramentas/gravar_auto.py            # compila e grava assim que a placa der uma brecha
    python ferramentas/gravar_auto.py --sem-compilar
    python ferramentas/gravar_auto.py --projeto ferramentas/servo_xiao   # teste isolado do pescoco

Toda ESP32-S3 aparece por um instante como 303A:1001 (USB do proprio chip) quando reinicia. O script fica
olhando e, nessa brecha, chama o esptool, que segura o chip em modo de gravacao. Se a placa estiver num
firmware antigo (TinyUSB, 2886:xxxx), ele provoca o reinicio abrindo a porta; se nao bastar, basta
desplugar e plugar o cabo, sem botao. Com o firmware atual (USB nativa) grava direto.
"""
import os, subprocess, sys, time

import serial
import serial.tools.list_ports as lp

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAM = os.path.join(RAIZ, "cam")
ENV = "xiao_s3_sense"
# --projeto DIR: grava outro firmware PlatformIO (ex.: ferramentas\servo_xiao, ambiente "xiao")
if "--projeto" in sys.argv:
    CAM = os.path.abspath(os.path.join(RAIZ, sys.argv[sys.argv.index("--projeto") + 1]))
    ENV = "xiao"
CORE = os.environ.get("PLATFORMIO_CORE_DIR") or (r"C:\pio-mini" if os.path.isdir(r"C:\pio-mini")
                                                 else os.path.join(os.path.expanduser("~"), ".platformio"))
PRAZO = 30 * 60


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def imagens():
    b = os.path.join(CAM, ".pio", "build", ENV)
    boot_app0 = os.path.join(CORE, "packages", "framework-arduinoespressif32", "tools", "partitions", "boot_app0.bin")
    r = [("0x0", os.path.join(b, "bootloader.bin")), ("0x8000", os.path.join(b, "partitions.bin")),
         ("0xe000", boot_app0), ("0x10000", os.path.join(b, "firmware.bin"))]
    falta = [f for _, f in r if not os.path.exists(f)]
    if falta:
        sys.exit("Faltam arquivos (compile antes): " + "; ".join(falta))
    return [x for par in r for x in par]


def grava(porta):
    # esptool >= 4.6 (pip install "esptool>=4.8,<5"): o 4.5.1 do PlatformIO nao desliga o watchdog do chip no
    # USB nativo, e o chip reiniciava no meio da gravacao, ~9 s depois de entrar no modo (30/11/2026).
    cmd = [sys.executable, "-m", "esptool", "--chip", "esp32s3", "--port", porta, "--baud", "921600",
           "--before", "no_reset", "--after", "hard_reset", "write_flash", "-z",
           "--flash_mode", "dio", "--flash_freq", "80m", "--flash_size", "8MB"] + imagens()
    return subprocess.run(cmd).returncode == 0


def provoca_reinicio(porta):
    try:
        s = serial.Serial()
        s.port, s.baudrate, s.dtr, s.rts = porta, 2000000, True, False
        s.open(); time.sleep(0.2); s.dtr = False; s.close()
    except Exception as e:
        log("nao consegui abrir", porta, "-", str(e)[:60])


def segura_em_gravacao(porta, prazo=1.5):
    """Na brecha (USB do proprio chip) manda na hora a sequencia DTR/RTS que reinicia o chip PARADO em modo
    de gravacao (a mesma do esptool para USB-Serial-JTAG), repetindo enquanto a porta existir. Feito aqui,
    sem subprocess: a brecha dura pouco e o esptool demorava para abrir a porta (30/11/2026)."""
    t0, enviadas = time.time(), 0
    while time.time() - t0 < prazo:
        try:
            s = serial.Serial()
            s.port, s.baudrate, s.write_timeout = porta, 115200, 0.2
            s.dtr = s.rts = False
            s.open()
        except Exception as e:
            erro = str(e)[:50]
            time.sleep(0.005)
            continue
        log("  porta aberta em %.0f ms; sequencia de gravacao" % ((time.time() - t0) * 1000))
        try:
            s.rts = False; s.dtr = False; time.sleep(0.1)
            s.dtr = True; s.rts = False; time.sleep(0.1)
            s.rts = True; s.dtr = False; s.rts = True; time.sleep(0.1)
            s.dtr = False; s.rts = False
            enviadas += 1
        except Exception as e:
            log("  sequencia interrompida:", str(e)[:60])
        try:
            s.close()
        except Exception:
            pass
        return enviadas > 0
    log("  nao abri a porta a tempo (%s)" % erro if "erro" in dir() else "  a porta sumiu antes de abrir")
    return False


def porta_nativa_estavel(segundos=1.5, prazo=10):
    t0, desde = time.time(), None
    while time.time() - t0 < prazo:
        n = [p.device for p in lp.comports() if p.vid == 0x303A]
        if n:
            desde = desde or time.time()
            if time.time() - desde >= segundos:
                return n[0]
        else:
            desde = None
        time.sleep(0.1)
    return None


def main():
    if "--sem-compilar" not in sys.argv:
        env = dict(os.environ, PLATFORMIO_CORE_DIR=CORE, PYTHONIOENCODING="utf-8")
        # pelo python do PlatformIO, nao pelo pio.exe: o controle de aplicativos do Windows bloqueou o
        # pio.exe em 09/12/2026 ("Uma politica de Controle de Aplicativo bloqueou este arquivo")
        py_pio = os.path.join(os.path.expanduser("~"), ".platformio", "penv", "Scripts", "python.exe")
        pio = [py_pio, "-m", "platformio"] if os.path.exists(py_pio) else ["pio"]
        if subprocess.run(pio + ["run", "-d", CAM, "-e", ENV], env=env).returncode:
            sys.exit("A compilacao falhou: nada foi gravado.")
    imagens()
    t0, ultimo, tentativas = time.time(), 0.0, 0
    log("esperando a placa aparecer no USB (%s, ambiente %s)" % (CAM, ENV))
    while time.time() - t0 < PRAZO:
        portas = lp.comports()
        nativa = [p.device for p in portas if p.vid == 0x303A]
        antiga = [p.device for p in portas if p.vid == 0x2886]
        if nativa:
            log("brecha em", nativa[0], "- segurando o chip em modo de gravacao")
            segura_em_gravacao(nativa[0])
            porta = porta_nativa_estavel()
            if porta is None:
                log("o chip nao ficou em modo de gravacao; espero a proxima brecha")
                continue
            log("modo de gravacao estavel em", porta, "- gravando")
            if grava(porta):
                log("GRAVADO")
                return
            tentativas += 1
            log("falhou (tentativa %d); continuo esperando" % tentativas)
            time.sleep(1)
        elif antiga and time.time() - ultimo > 20:
            ultimo = time.time()
            log("firmware antigo em", antiga[0], "- provocando o reinicio")
            provoca_reinicio(antiga[0])
        time.sleep(0.02)
    sys.exit("30 min sem conseguir gravar.")


if __name__ == "__main__":
    main()
