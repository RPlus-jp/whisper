# -*- coding: utf-8 -*-
"""
User settings management
"""

import json
import os
from typing import Optional

SETTINGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "settings.json")


def load_settings() -> dict:
    """Load settings from file"""
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_settings(settings: dict) -> None:
    """Save settings to file"""
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
    except IOError:
        pass


def get_default_audio_device() -> Optional[int]:
    """Get default audio device index"""
    settings = load_settings()
    return settings.get("audio_device_index")


def set_default_audio_device(device_index: int) -> None:
    """Set default audio device index"""
    settings = load_settings()
    settings["audio_device_index"] = device_index
    save_settings(settings)
