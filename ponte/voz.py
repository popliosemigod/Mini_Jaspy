"""Voz do Jaspy: texto -> PCM 16 bits mono 16 kHz (o formato que o alto-falante da placa toca).

Ordem de tentativa (a primeira que funcionar):
  1. ElevenLabs  - voz neural mais usada em projetos de IA; precisa de ELEVENLABS_API_KEY (ponte/.env)
  2. edge-tts    - vozes neurais da Microsoft (pt-BR-AntonioNeural etc.); gratis, precisa de internet
  3. Maria       - voz do Windows (offline, robotica): so para quando nao houver internet

Configuracao em ponte/.env (fora do GitHub):
  ELEVENLABS_API_KEY=...
  ELEVENLABS_VOICE_ID=pNInz6obpgDQGcFmaJgB     # "Adam" (voz pronta da biblioteca). Troque na Voice Library.
  ELEVENLABS_MODEL=eleven_flash_v2_5          # modelo de baixa latencia, multilingue (pt-BR)
  JASPY_VOZ_EDGE=pt-BR-AntonioNeural          # reserva gratis
  JASPY_VOZ=auto                              # auto | elevenlabs | edge | maria
Nao use voz clonada de pessoa real sem autorizacao.
"""
import asyncio, hashlib, json, os, subprocess, sys, tempfile, time, urllib.request, wave

import numpy as np

RATE = 16000
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "cache_voz")     # frases ja sintetizadas (fora do GitHub)


def log(*a):
    print(time.strftime("%H:%M:%S"), "[voz]", *a, flush=True)


def load_env(path=os.path.join(HERE, ".env")):
    """Le ponte/.env (CHAVE=valor) para os.environ, sem sobrescrever o que ja existe."""
    if not os.path.exists(path):
        return
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env()


# ------------------------------------------------------------------ motores
def _elevenlabs(text):
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("sem ELEVENLABS_API_KEY")
    voice = os.environ.get("ELEVENLABS_VOICE_ID", "pNInz6obpgDQGcFmaJgB")
    model = os.environ.get("ELEVENLABS_MODEL", "eleven_flash_v2_5")
    body = json.dumps({"text": text, "model_id": model,
                       "voice_settings": {"stability": 0.45, "similarity_boost": 0.8}}).encode()
    req = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_16000",
        data=body, headers={"xi-api-key": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()          # ja vem em PCM16 mono 16 kHz


def _edge(text):
    import edge_tts, miniaudio   # pip install edge-tts miniaudio
    voice = os.environ.get("JASPY_VOZ_EDGE", "pt-BR-AntonioNeural")
    d = tempfile.mkdtemp(prefix="jaspy_tts_")
    mp3 = os.path.join(d, "fala.mp3")
    asyncio.run(edge_tts.Communicate(text, voice, rate="+8%").save(mp3))
    snd = miniaudio.decode_file(mp3, output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=RATE)
    return np.asarray(snd.samples, dtype=np.int16).tobytes()


TTS_PS = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$t = [IO.File]::ReadAllText($args[0], [Text.Encoding]::UTF8)
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $s.SelectVoice('Microsoft Maria Desktop') } catch {}
$s.Rate = 1
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($args[1], $f)
$s.Speak($t)
$s.Dispose()
"""


def _maria(text):
    if sys.platform != "win32":
        raise RuntimeError("voz Maria so existe no Windows")
    d = tempfile.mkdtemp(prefix="jaspy_tts_")
    tf, wf, pf = (os.path.join(d, n) for n in ("fala.txt", "fala.wav", "tts.ps1"))
    open(tf, "w", encoding="utf-8").write(text)
    open(pf, "w", encoding="utf-8-sig").write(TTS_PS)
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", pf, tf, wf],
                   check=True, capture_output=True)
    with wave.open(wf) as w:
        return w.readframes(w.getnframes())


ENGINES = {"elevenlabs": _elevenlabs, "edge": _edge, "maria": _maria}
_failed_until = {}   # motor -> instante ate quando nao tentar de novo (evita esperar timeout a toda fala)


def _polish(pcm: bytes) -> bytes:
    """Ajuste para alto-falante pequeno: corta graves (< ~180 Hz, so viram distorcao/chiado), tira o
    silencio das pontas e normaliza o pico. O volume final e decidido na placa (com teto)."""
    a = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    if a.size == 0:
        return pcm
    # passa-altas de 1a ordem ~180 Hz
    rc = 1.0 / (2 * np.pi * 180.0); dt = 1.0 / RATE; al = rc / (rc + dt)
    y = np.empty_like(a); prev_x = prev_y = 0.0
    for i in range(a.size):
        prev_y = al * (prev_y + a[i] - prev_x); prev_x = a[i]; y[i] = prev_y
    idx = np.where(np.abs(y) > 300)[0]
    if idx.size:
        y = y[max(idx[0] - 800, 0): idx[-1] + 1600]
    peak = float(np.max(np.abs(y))) or 1.0
    y = y * (26000.0 / peak)
    return np.clip(y, -32768, 32767).astype(np.int16).tobytes()


def synthesize(text: str, cache=True) -> tuple[bytes, str]:
    """Devolve (pcm16_mono_16k, motor_usado)."""
    pref = os.environ.get("JASPY_VOZ", "auto").lower()
    order = ["elevenlabs", "edge", "maria"] if pref == "auto" else [pref] + [e for e in ENGINES if e != pref]
    key = hashlib.sha1(("|".join(order) + "|" + os.environ.get("ELEVENLABS_VOICE_ID", "") + "|" + text).encode()).hexdigest()
    path = os.path.join(CACHE, key + ".pcm")
    if cache and os.path.exists(path):
        return open(path, "rb").read(), "cache"
    last = None
    for name in order:
        if _failed_until.get(name, 0) > time.time():
            continue
        try:
            t = time.time()
            pcm = _polish(ENGINES[name](text))
            log(f"{name} ({time.time() - t:.1f}s)")
            if cache and len(text) <= 80:     # frases curtas se repetem muito: guarda
                os.makedirs(CACHE, exist_ok=True)
                open(path, "wb").write(pcm)
            return pcm, name
        except Exception as e:
            last = e
            _failed_until[name] = time.time() + (600 if "sem ELEVENLABS" in str(e) else 60)
            log(f"{name} indisponivel: {e}")
    raise RuntimeError(f"nenhuma voz funcionou ({last})")


def to_wav(pcm: bytes, path: str):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm)
    return path


if __name__ == "__main__":
    txt = " ".join(sys.argv[1:]) or "Mestre, Jaspy pronto. Falar comigo."
    pcm, eng = synthesize(txt, cache=False)
    out = to_wav(pcm, os.path.join(tempfile.gettempdir(), "jaspy_voz_teste.wav"))
    print(f"{eng}: {len(pcm) / 2 / RATE:.1f}s -> {out}")
