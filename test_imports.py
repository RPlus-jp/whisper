# -*- coding: utf-8 -*-
import sys
print(f"Python: {sys.executable}")
print(f"Version: {sys.version}")
print()

try:
    print("Testing imports...")

    print("  config...", end=" ")
    from config import AppConfig, AudioConfig, VADConfig, WhisperConfig, HotkeyConfig
    print("OK")

    print("  audio_recorder...", end=" ")
    from audio_recorder import list_audio_devices
    print("OK")

    print("  app...", end=" ")
    from app import WhisperApp
    print("OK")

    print("  settings...", end=" ")
    from settings import get_default_audio_device
    print("OK")

    print()
    print("All imports successful!")

except Exception as e:
    print(f"FAILED")
    print(f"Error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
