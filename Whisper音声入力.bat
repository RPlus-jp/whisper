@echo off
cd /d "F:\projects\whisper"
set PYTHONUTF8=1
echo ========================================
echo Whisper Voice Input Starting...
echo ========================================
echo.
venv\Scripts\python.exe -u main.py
echo.
echo ========================================
echo Exit code: %errorlevel%
echo ========================================
pause
