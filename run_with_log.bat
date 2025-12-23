@echo off
cd /d "F:\projects\whisper"
set PYTHONUTF8=1
echo Starting Whisper... > startup_log.txt
echo %date% %time% >> startup_log.txt
venv\Scripts\python.exe -u main.py >> startup_log.txt 2>&1
echo Exit code: %errorlevel% >> startup_log.txt
