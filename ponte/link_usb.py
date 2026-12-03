"""Link binario com a placa pelo cabo USB - ver cam/src/link.h.

XIAO ESP32-S3 Sense: USB nativa do chip (VID 0x303A, Espressif). Freenove antiga: CH343 (VID 0x1A86).

Quadro: [0xA5][0x5A][tipo:1][tamanho:2 LE][dados][xor dos dados:1]
Placa -> PC: 'M' microfone, 'L' log, 'J' JPEG, 'F' JSON de rostos/estado, 'S' estatisticas
PC -> placa: 'B' inicio de fala, 'A' PCM do alto-falante, 'E' fim de fala, 'C' comando em texto
"""
import json, queue, threading, time

import serial
import serial.tools.list_ports

BAUD = 2000000          # ignorado pela USB nativa da XIAO; usado pelo CH343 da Freenove
ESPRESSIF_VID = 0x303A  # XIAO ESP32-S3 (USB nativa)
CH343_VID = 0x1A86      # Freenove ESP32-S3 CAM (conversor CH343)


def find_port():
    ports = list(serial.tools.list_ports.comports())
    for vid in (ESPRESSIF_VID, CH343_VID):
        for p in ports:
            if p.vid == vid:
                return p.device
    return None


class UsbRobot:
    """Mesma interface do Robot (Wi-Fi) do robo.py, mas tudo pelo cabo USB."""

    def __init__(self, port=None, on_log=None):
        self.port = port or find_port()
        if not self.port:
            raise RuntimeError("placa nao encontrada em nenhuma porta USB (XIAO ESP32-S3 / CH343)")
        self.ser = self._open()
        self.tx_lock = threading.Lock()
        self.on_log = on_log or (lambda t: None)
        self.mic_q = queue.Queue(maxsize=500)  # ~10 s
        self._mic_wanted = False
        self._jpeg = None; self._jpeg_ev = threading.Event()
        self._faces = None; self._faces_ev = threading.Event()
        self._stats = None; self._stats_ev = threading.Event()
        self.bad_frames = 0
        self.ultimo_mic = time.time()   # ultimo quadro 'M' recebido (vigia do link)
        self.reinicios = 0
        self.escrita_travada = False
        self.ultimo_quadro = time.time()
        threading.Thread(target=self._rx, daemon=True).start()
        threading.Thread(target=self._keepalive, daemon=True).start()
        self.host = f"USB {self.port}"
        import atexit
        atexit.register(self.tchau)   # saida normal: a placa desarma o vigia e nao se reinicia a toa

    def tchau(self):
        """Avisa a placa que o PC saiu de proposito (o vigia dela so reinicia quando o PC some de repente)."""
        try:
            self.cmd("tchau")
            time.sleep(0.1)
        except Exception:
            pass

    def _open(self):
        s = serial.Serial()
        s.port, s.baudrate, s.timeout = self.port, BAUD, 0.1
        # escrita com prazo: em 02/12/2026 a placa parou de ler, o write ficou preso para sempre segurando
        # o tx_lock, e o proprio vigia travou esperando a vez dele (nao reiniciou nada)
        s.write_timeout = 1.0
        s.dtr = False; s.rts = False  # nao reinicia a placa ao abrir
        s.open()
        return s

    def _reopen(self):
        """A USB nativa da XIAO some e volta a cada reinicio da placa: reabre a porta sozinho."""
        try:
            self.ser.close()
        except Exception:
            pass
        while True:
            time.sleep(1.0)
            try:
                self.port = find_port() or self.port
                self.ser = self._open()
                self.on_log(f"[link] porta {self.port} reaberta (a placa reiniciou)")
                self.ultimo_mic = time.time() + 30          # boot (~20 s) antes de vigiar o microfone
                threading.Thread(target=self._motivo_do_reinicio, daemon=True).start()
                return
            except Exception:
                continue

    # ---------------- baixo nivel ----------------
    def send(self, typ, data=b""):
        if isinstance(data, str):
            data = data.encode()
        x = 0
        for b in data:
            x ^= b
        frame = bytes([0xA5, 0x5A, ord(typ), len(data) & 0xFF, len(data) >> 8]) + data + bytes([x])
        with self.tx_lock:
            try:
                self.ser.write(frame)
            except serial.SerialTimeoutException:
                self.escrita_travada = True   # a placa parou de ler: o vigia reinicia
            except Exception:
                pass   # porta caiu (placa reiniciando): o _rx reabre

    def cmd(self, text):
        self.send("C", text)

    # Tamanho maximo de cada tipo de quadro. A USB nativa da XIAO (HWCDC) perde bytes no meio de quadros
    # grandes; um cabecalho estragado com tamanho absurdo fazia o leitor esperar para sempre e engolir todas
    # as respostas seguintes (30/11/2026: depois de uma foto, nenhum 'stats' voltava mais).
    MAX_LEN = {"M": 4096, "L": 1024, "S": 4096, "F": 8192, "J": 65535}

    def _rx(self):
        buf = bytearray()
        parado_desde = None
        while True:
            try:
                d = self.ser.read(8192)
            except Exception:
                self._reopen(); buf.clear(); continue
            if d:
                buf += d
            elif not buf:
                continue
            while True:
                i = buf.find(b"\xA5\x5A")
                if i < 0:
                    del buf[:-1]; break
                if i:
                    del buf[:i]
                if len(buf) < 5:
                    break
                typ = chr(buf[2]); n = buf[3] | (buf[4] << 8)
                if n > self.MAX_LEN.get(typ, 0):  # cabecalho estragado (tipo ou tamanho impossivel)
                    self.bad_frames += 1
                    del buf[:2]; continue
                if len(buf) < 6 + n:
                    # incompleto: se nada novo completar em 0,5 s, faltaram bytes -> descarta e ressincroniza
                    if d:
                        parado_desde = None
                    elif parado_desde is None:
                        parado_desde = time.time()
                    elif time.time() - parado_desde > 0.5:
                        self.bad_frames += 1
                        del buf[:2]; parado_desde = None; continue
                    break
                parado_desde = None
                payload = bytes(buf[5:5 + n]); chk = buf[5 + n]
                x = 0
                for b in payload:
                    x ^= b
                if x != chk:
                    self.bad_frames += 1
                    del buf[:2]; continue
                del buf[:6 + n]
                self._dispatch(typ, payload)

    def _dispatch(self, typ, p):
        self.ultimo_quadro = time.time()   # qualquer quadro: a placa esta viva (ou no boot, mandando log)
        if typ == "M":
            self.ultimo_mic = time.time()
            if self._mic_wanted:
                try:
                    self.mic_q.put_nowait(p)
                except queue.Full:
                    pass
        elif typ == "L":
            self.on_log(p.decode("utf-8", "replace"))
        elif typ == "J":
            self._jpeg = p; self._jpeg_ev.set()
        elif typ == "F":
            try:
                self._faces = json.loads(p)
            except ValueError:
                self._faces = None
            self._faces_ev.set()
        elif typ == "S":
            try:
                self._stats = json.loads(p)
            except ValueError:
                self._stats = None
            self._stats_ev.set()

    MOTIVOS = {1: "ligou", 3: "software/cabo", 4: "PANICO (erro no firmware)", 5: "watchdog", 6: "watchdog",
               7: "vigia/watchdog do RTC", 9: "QUEDA DE TENSAO (brownout)"}

    def _motivo_do_reinicio(self):
        """Depois de um reinicio inesperado, registra o porque (a linha [boot] se perde com a porta caida)."""
        fim = time.time() + 40
        while time.time() < fim:
            st = self.stats(1)
            if st is not None:
                m = st.get("boot_motivo")
                self.on_log(f"[link] placa de volta; motivo do reinicio: {self.MOTIVOS.get(m, m)}")
                return
            time.sleep(1)

    def reiniciar_placa(self):
        """Reinicia o chip pelo proprio cabo (sem botao), como o esptool faz: RTS alto com DTR baixo.
        No Windows o RTS so e aplicado junto com o DTR, por isso o DTR e reescrito depois de cada RTS."""
        self.reinicios += 1
        self.on_log(f"[link] placa sem responder: reiniciando pelo cabo (vez {self.reinicios})")
        with self.tx_lock:
            try:
                self.ser.dtr = False
                self.ser.rts = True; self.ser.dtr = self.ser.dtr
                time.sleep(0.1)
                self.ser.rts = False; self.ser.dtr = self.ser.dtr
            except Exception:
                pass   # a porta ja caiu: o _rx reabre quando a placa voltar

    def _keepalive(self):
        # Vigia: em 30/11/2026 a entrada da USB nativa travou uma vez (a placa mandava log, mas nao recebia
        # mais nada); so voltou reiniciando pelo cabo. Se o microfone foi pedido e parou de chegar, e a
        # placa nao responde 'stats', o PC reinicia a placa sozinho - ninguem precisa desplugar.
        ultimo_reinicio = 0.0
        while True:
            if not self._mic_wanted:
                self.cmd("oi")   # mantem o vigia da placa alimentado (sem nada do PC por 10 s ela se reinicia)
            if self._mic_wanted:
                try:
                    self.cmd("mic 1")
                except Exception:
                    pass
                # so reinicia se a placa estiver MUDA (nem log chegando): mandando log ela esta viva ou no
                # boot (02/12/2026: o PC reiniciava a placa no meio do boot, em ciclo)
                muda = time.time() - self.ultimo_quadro > 8
                if time.time() - self.ultimo_mic > 8 and time.time() - ultimo_reinicio > 60 \
                        and (self.escrita_travada or muda):
                    if self.escrita_travada or self.stats(2) is None:
                        self.escrita_travada = False
                        ultimo_reinicio = time.time()
                        self.reiniciar_placa()
                        self.ultimo_mic = time.time() + 30   # boot (cadastro do rosto) leva ~20 s
            time.sleep(1.5)

    # ---------------- interface do robo ----------------
    def status(self, timeout=2):
        self._faces_ev.clear(); self.cmd("faces")
        return self._faces if self._faces_ev.wait(timeout) else None

    def stats(self, timeout=2):
        self._stats_ev.clear(); self.cmd("stats")
        return self._stats if self._stats_ev.wait(timeout) else None

    def capture(self, timeout=7):
        # A USB nativa da XIAO perde alguns quadros grandes: tenta de novo uma vez, com metade do prazo.
        for prazo in (timeout, max(3, timeout // 2)):
            self._jpeg_ev.clear(); self.cmd("capture")
            if self._jpeg_ev.wait(prazo) and self._jpeg:
                return self._jpeg
        return None

    def wake(self, ms=20000):
        self.cmd(f"wake {int(ms)}")

    def gesture(self, g):
        self.cmd(f"gesture {g}")

    def look(self, pan, tilt):
        self.cmd(f"servo {int(pan)} {int(tilt)}")

    def track(self, on):
        """Pescoco segue o rosto (so durante a conversa)."""
        self.cmd(f"track {1 if on else 0}")

    def sleep_camera(self):
        """Camera dorme ja (o 'wake 0' nao acorda; ela dorme pelo tempo ocioso do firmware)."""
        self.cmd("wake 0")

    def echo(self, on):
        self.cmd(f"echo {1 if on else 0}")

    def hmm(self, variante=-1):
        """'Hmmm' gerado na propria placa (instantaneo) + cabeca inclinada pensando."""
        self.cmd(f"hmm {int(variante)}")

    def hmm_stop(self):
        self.cmd("hmm_stop")

    def volume(self, pct):
        """Volume da placa em %. A placa nunca passa do teto SPK_VOLUME_MAX (robo.h)."""
        self.cmd(f"volume {int(pct)}")

    def play(self, pcm: bytes):
        """Envia a fala em blocos de 20 ms, um pouco mais rapido que o tempo real."""
        PKT = 640
        self.send("B")
        t0 = time.time()
        for k, i in enumerate(range(0, len(pcm), PKT)):
            while k * 0.02 > (time.time() - t0) * 1.5 + 0.5:
                time.sleep(0.005)
            self.send("A", pcm[i:i + PKT])
        self.send("E")

    def wait_silence(self, max_wait):
        end = time.time() + max_wait
        time.sleep(0.4)
        while time.time() < end:
            st = self.status(1)
            if st is not None and not st.get("speaking"):
                return
            time.sleep(0.15)

    def mic_chunks(self):
        """Gerador de PCM do microfone (blocos de 20 ms)."""
        if not self._mic_wanted:            # o Ears reconecta a cada 3 s sem audio: nao zera o vigia
            self.ultimo_mic = time.time()
        self._mic_wanted = True
        self.cmd("mic 1")
        while True:
            try:
                yield self.mic_q.get(timeout=3)
            except queue.Empty:
                raise ConnectionError("a placa nao esta enviando audio pelo USB")

    def mic_stop(self):
        self._mic_wanted = False
        self.cmd("mic 0")
        while not self.mic_q.empty():
            self.mic_q.get_nowait()
