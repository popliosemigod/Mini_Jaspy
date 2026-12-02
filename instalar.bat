@echo off
chcp 65001 >nul
REM Prepara o projeto do robo numa maquina nova (Windows). Rode com dois cliques ou no terminal.
REM Detalhes: RELATORIO_CONTINUIDADE.md, secao "Levar para outra maquina".
cd /d "%~dp0"

echo === 1/4 Python ===
where python >nul 2>nul || (echo [ERRO] Python nao encontrado. Instale o Python 3.11+ em python.org ^(marque "Add to PATH"^) e rode de novo. & pause & exit /b 1)
python --version

echo === 2/4 Ambiente da ponte (ponte\.venv) ===
if exist ponte\.venv rmdir /s /q ponte\.venv
python -m venv ponte\.venv || (echo [ERRO] falha ao criar o venv & pause & exit /b 1)
ponte\.venv\Scripts\python -m pip install --upgrade pip
ponte\.venv\Scripts\python -m pip install faster-whisper numpy pyserial edge-tts miniaudio yt-dlp imageio-ffmpeg "esptool>=4.8,<5" || (echo [ERRO] falha no pip install & pause & exit /b 1)

echo === 3/4 Baixando os modelos Whisper small (~480 MB) e tiny (~75 MB, palavra "Jaspy"), so na primeira vez ===
ponte\.venv\Scripts\python -c "from faster_whisper import WhisperModel; [WhisperModel(m, device='cpu', compute_type='int8', download_root=r'ponte\modelos') for m in ('small','tiny')]; print('Whisper OK')"

echo === 4/4 Verificacoes ===
where claude >nul 2>nul && (echo Claude Code: OK) || (echo [AVISO] comando 'claude' nao encontrado: instale o Claude Code e faca login - ele e o cerebro do robo.)
if exist ponte\.env (echo ponte\.env: OK) else (copy ponte\env_exemplo.txt ponte\.env >nul & echo [AVISO] criei ponte\.env: coloque a ELEVENLABS_API_KEY para a voz ElevenLabs ^(sem ela usa a voz gratis edge-tts^))
powershell -NoProfile -Command "Add-Type -AssemblyName System.Speech; $v=(New-Object System.Speech.Synthesis.SpeechSynthesizer).GetInstalledVoices() | %% { $_.VoiceInfo.Name }; if ($v -match 'Maria') { 'Voz reserva offline Microsoft Maria (pt-BR): OK' } else { '[AVISO] voz Maria nao instalada (so e usada sem internet): Configuracoes > Hora e idioma > Fala > Portugues (Brasil)' }"
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (echo Chrome: OK) else (echo [AVISO] Chrome nao encontrado no lugar padrao: o Jaspy usa o navegador padrao)
where pio >nul 2>nul || if not exist "%USERPROFILE%\.platformio\penv\Scripts\pio.exe" echo [AVISO] PlatformIO nao encontrado: so e necessario para REGRAVAR a placa ^(instale a extensao PlatformIO IDE no VS Code^).
ponte\.venv\Scripts\python -c "import serial.tools.list_ports as l; p=[x.device for x in l.comports() if x.vid in (0x303A, 0x1A86)]; print('Placa (XIAO ESP32-S3) em: ' + (', '.join(p) if p else 'NAO ENCONTRADA - conecte o cabo USB-C (de dados, nao so de carga)'))"

echo.
echo Para regravar a placa (sem botao, sem desplugar):
echo    ponte\.venv\Scripts\python ferramentas\gravar_auto.py
echo.
echo Pronto! Para conversar com o robo:
echo    ponte\.venv\Scripts\python ponte\robo.py
echo e diga: "Jaspy, que horas sao?"
pause
