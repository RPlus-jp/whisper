# -*- coding: utf-8 -*-
"""
Main Application
Hotkey control, system tray, and component integration.
"""

import queue
import logging
import time
import sys
import io
import os
import threading
from typing import Optional, List, Tuple

import keyboard
import pystray
import pyaudio
from PIL import Image

from config import AppConfig, get_default_config
from audio_recorder import AudioRecorder
from transcriber import Transcriber, warm_up_model
from text_input import TextInputHandler
from settings import set_default_audio_device

logger = logging.getLogger(__name__)


import subprocess


class RecordingOverlay:
    """録音中/一時停止中を示すオーバーレイインジケーター（別プロセスでTkinterウィンドウを表示）"""

    def __init__(self):
        self._process = None

    def start(self):
        """Start (no-op, process is started on show)"""
        pass

    def stop(self):
        """Stop the overlay"""
        self.hide()

    def show(self):
        """Show the recording indicator (red circle)"""
        self._show_indicator("#FF3333", "#FF0000")

    def show_paused(self):
        """Show the paused indicator (gray circle)"""
        self._show_indicator("#666666", "#888888")

    def _show_indicator(self, fill_color: str, outline_color: str):
        """Show the indicator by starting a subprocess"""
        # Hide existing overlay first
        self.hide()

        # Python code to run in subprocess
        code = f'''
import tkinter as tk
root = tk.Tk()
root.overrideredirect(True)
root.attributes("-topmost", True)
root.attributes("-transparentcolor", "black")
size = 40
screen_width = root.winfo_screenwidth()
x = screen_width - size - 60
y = 20
root.geometry(f"{{size}}x{{size}}+{{x}}+{{y}}")
canvas = tk.Canvas(root, width=size, height=size, bg="black", highlightthickness=0)
canvas.pack()
canvas.create_oval(5, 5, size-5, size-5, fill="{fill_color}", outline="{outline_color}", width=2)
root.mainloop()
'''
        try:
            self._process = subprocess.Popen(
                [sys.executable, "-c", code],
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except Exception as e:
            logger.debug(f"Failed to show overlay: {e}")

    def hide(self):
        """Hide the indicator by terminating the subprocess"""
        if self._process is not None:
            try:
                self._process.terminate()
                self._process.wait(timeout=1)
            except:
                try:
                    self._process.kill()
                except:
                    pass
            self._process = None


# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')


def get_input_devices() -> List[Tuple[int, str]]:
    """Get list of audio input devices"""
    devices = []
    seen_names = set()
    p = pyaudio.PyAudio()
    for i in range(p.get_device_count()):
        info = p.get_device_info_by_index(i)
        if info["maxInputChannels"] > 0:
            name = info["name"]
            # PyAudioはCP932(Shift-JIS)でデバイス名を返すことがある
            # 文字化けしている場合はデコードし直す
            try:
                if isinstance(name, str):
                    # Latin-1として解釈し、CP932としてデコード
                    name = name.encode('latin-1').decode('cp932')
            except (UnicodeDecodeError, UnicodeEncodeError):
                pass  # デコード失敗時はそのまま使用
            # Filter duplicates and keep reasonable length
            if name not in seen_names and len(name) < 50:
                seen_names.add(name)
                devices.append((i, name))
    p.terminate()
    return devices


class WhisperApp:
    """
    Whisper Voice Input Application with System Tray
    """

    def __init__(self, config: Optional[AppConfig] = None):
        """
        Args:
            config: App config (None for default)
        """
        self.config = config or get_default_config()

        # Queues (inter-thread communication)
        self._audio_queue: queue.Queue = queue.Queue()
        self._text_queue: queue.Queue = queue.Queue()

        # Components
        self._recorder: Optional[AudioRecorder] = None
        self._transcriber: Optional[Transcriber] = None
        self._text_handler: Optional[TextInputHandler] = None

        # System tray
        self._tray_icon: Optional[pystray.Icon] = None
        self._icon_normal: Optional[Image.Image] = None
        self._icon_recording: Optional[Image.Image] = None
        self._icon_paused: Optional[Image.Image] = None

        # Audio devices
        self._audio_devices: List[Tuple[int, str]] = []
        self._current_device_index: Optional[int] = None

        # State
        self._running = False
        self._paused = False  # 一時停止状態

        # Double-tap detection
        self._last_key_time = 0
        self._double_tap_threshold = 0.3  # 300ms以内に2回押すとダブルタップ

        # Recording overlay indicator
        self._overlay = RecordingOverlay()

    def _setup_logging(self):
        """Setup logging"""
        level = getattr(logging, self.config.log_level.upper(), logging.INFO)
        logging.basicConfig(
            level=level,
            format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )

    def _load_icons(self):
        """Load tray icons"""
        # Get script directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        icon_path = os.path.join(script_dir, "modern_glow_icon.ico")

        if os.path.exists(icon_path):
            self._icon_normal = Image.open(icon_path)
            # Create recording icon (red tint)
            self._icon_recording = self._create_recording_icon()
        else:
            # Fallback: create simple icons
            self._icon_normal = self._create_simple_icon((0, 255, 213))
            self._icon_recording = self._create_simple_icon((255, 80, 80))

        # Paused icon (gray)
        self._icon_paused = self._create_simple_icon((100, 100, 100))

    def _create_simple_icon(self, color):
        """Create a simple colored icon"""
        size = 64
        img = Image.new('RGBA', (size, size), (20, 20, 30, 255))
        # Draw a simple circle
        from PIL import ImageDraw
        draw = ImageDraw.Draw(img)
        margin = 12
        draw.ellipse([margin, margin, size-margin, size-margin], fill=color)
        return img

    def _create_recording_icon(self):
        """Create recording state icon (red)"""
        return self._create_simple_icon((255, 80, 80))

    def _create_volume_meter_icon(self, level: int):
        """Create volume meter icon (level: 0-100)"""
        from PIL import ImageDraw
        size = 64
        img = Image.new('RGBA', (size, size), (20, 20, 30, 255))
        draw = ImageDraw.Draw(img)

        # Draw meter bars (5 bars)
        bar_width = 8
        bar_gap = 4
        total_width = 5 * bar_width + 4 * bar_gap
        start_x = (size - total_width) // 2
        bottom_y = size - 10
        max_height = size - 20

        for i in range(5):
            bar_x = start_x + i * (bar_width + bar_gap)
            bar_threshold = (i + 1) * 20  # 20, 40, 60, 80, 100

            if level >= bar_threshold:
                # Full bar
                bar_height = max_height * (i + 1) // 5
                if i < 2:
                    color = (0, 255, 100)  # Green
                elif i < 4:
                    color = (255, 255, 0)  # Yellow
                else:
                    color = (255, 50, 50)  # Red
            elif level >= bar_threshold - 20:
                # Partial bar
                bar_height = max_height * (i + 1) // 5
                ratio = (level - (bar_threshold - 20)) / 20
                bar_height = int(bar_height * ratio)
                if i < 2:
                    color = (0, 255, 100)
                elif i < 4:
                    color = (255, 255, 0)
                else:
                    color = (255, 50, 50)
            else:
                # Empty bar (dark)
                bar_height = max_height * (i + 1) // 5
                color = (40, 40, 50)

            if bar_height > 0:
                draw.rectangle(
                    [bar_x, bottom_y - bar_height, bar_x + bar_width, bottom_y],
                    fill=color
                )

        return img

    def _on_volume_update(self, level: int):
        """Callback for volume level updates"""
        # アイコン更新は録音開始/終了時のみ行う（頻繁な更新は不安定になる）
        pass

    def _update_tray_icon(self, state: str = "normal"):
        """Update tray icon based on state

        Args:
            state: "normal", "recording", or "paused"
        """
        if self._tray_icon:
            try:
                if state == "paused":
                    self._tray_icon.icon = self._icon_paused
                    self._tray_icon.title = "Whisper - Paused"
                elif state == "recording":
                    self._tray_icon.icon = self._icon_recording
                    self._tray_icon.title = "Whisper - Recording..."
                else:
                    self._tray_icon.icon = self._icon_normal
                    self._tray_icon.title = "Whisper - Ready"
            except Exception as e:
                logger.debug(f"Failed to update tray icon: {e}")

    def _on_speech_start(self):
        """Callback when speech starts"""
        logger.info("[*] Speech detected...")

    def _on_speech_end(self):
        """Callback when speech ends"""
        logger.info("[*] Speech ended, recognizing...")

    def _on_transcribe_start(self):
        """Callback when transcription starts"""
        pass

    def _on_transcribe_end(self, text: str):
        """Callback when transcription ends"""
        if text:
            logger.info(f"[OK] Result: {text}")
        else:
            logger.info("[--] Failed (empty or hallucination)")

    def _initialize_components(self):
        """Initialize components"""
        self._current_device_index = self.config.audio.device_index

        # Audio recorder
        self._recorder = AudioRecorder(
            audio_config=self.config.audio,
            vad_config=self.config.vad,
            output_queue=self._audio_queue,
            on_speech_start=self._on_speech_start,
            on_speech_end=self._on_speech_end,
            on_volume_update=self._on_volume_update,
        )

        # Transcriber
        self._transcriber = Transcriber(
            config=self.config.whisper,
            input_queue=self._audio_queue,
            output_queue=self._text_queue,
            on_transcribe_start=self._on_transcribe_start,
            on_transcribe_end=self._on_transcribe_end,
        )

        # Text input handler
        self._text_handler = TextInputHandler(
            input_queue=self._text_queue,
        )

    def _change_audio_device(self, device_index: int, device_name: str):
        """Change audio input device"""
        logger.info(f"Changing audio device to: [{device_index}]")

        # Stop current recorder
        if self._recorder:
            self._recorder.stop()

        # Update config
        self.config.audio.device_index = device_index
        self._current_device_index = device_index

        # Create new recorder
        self._recorder = AudioRecorder(
            audio_config=self.config.audio,
            vad_config=self.config.vad,
            output_queue=self._audio_queue,
            on_speech_start=self._on_speech_start,
            on_speech_end=self._on_speech_end,
            on_volume_update=self._on_volume_update,
        )
        self._recorder.start()

        # Update tray menu
        if self._tray_icon:
            self._tray_icon.menu = self._create_tray_menu()

        # Save as default
        set_default_audio_device(device_index)
        logger.info(f"Audio device changed to index: {device_index} (saved as default)")

    def _setup_hotkeys(self):
        """Setup hotkeys"""
        hotkey_config = self.config.hotkey
        target_key = hotkey_config.push_to_talk_key

        def on_double_tap(e):
            """ダブルタップで一時停止/再開"""
            if e.name != target_key:
                return

            current_time = time.time()
            time_diff = current_time - self._last_key_time
            self._last_key_time = current_time

            # ダブルタップ判定
            if time_diff < self._double_tap_threshold:
                self._toggle_pause()

        # ダブルタップモード（デフォルト）
        keyboard.on_press_key(
            hotkey_config.push_to_talk_key,
            on_double_tap,
        )

        # Quit key
        keyboard.add_hotkey(
            hotkey_config.quit_key,
            self._request_quit,
        )

        logger.info(
            f"Hotkeys registered: "
            f"Pause/Resume={hotkey_config.push_to_talk_key} (double-tap), "
            f"Quit={hotkey_config.quit_key}"
        )

    def _pause(self):
        """一時停止: 録音停止、モデルアンロード"""
        if self._paused:
            return

        self._paused = True
        logger.info("[PAUSE] Pausing...")

        # 録音を停止
        if self._recorder:
            self._recorder.deactivate()
            self._recorder.stop()

        # Whisperモデルをアンロード
        if self._transcriber:
            self._transcriber.stop()
            self._transcriber.unload_model()

        # VADモデルをアンロード
        if self._recorder and self._recorder.vad:
            self._recorder.vad.unload_model()

        # UI更新
        self._update_tray_icon("paused")
        self._overlay.hide()  # OFF時は●を完全に消す

        print("\n" + "=" * 30)
        print("     ⏸ 一時停止中")
        print("     (モデルをアンロードしました)")
        print("=" * 30)
        logger.info("[PAUSE] Paused - models unloaded")

    def _resume(self):
        """再開: モデルリロード、録音開始"""
        if not self._paused:
            return

        print("\n" + "-" * 30)
        print("     ▶ 再開中...")
        print("-" * 30)
        logger.info("[RESUME] Resuming...")

        # VADモデルをリロード
        if self._recorder and self._recorder.vad:
            self._recorder.vad.load_model()

        # Whisperモデルをリロード
        if self._transcriber:
            print("[*] Loading Whisper model...")
            self._transcriber.load_model()
            print("[*] Warming up model...")
            warm_up_model(self._transcriber._model, self.config.whisper)
            self._transcriber.start()

        # 録音を再開（常時アクティブ）
        if self._recorder:
            self._recorder.start()
            self._recorder.activate()

        self._paused = False

        # UI更新
        self._update_tray_icon("recording")
        self._overlay.show()

        print("\n" + "=" * 30)
        print("     ● 動作中")
        print("=" * 30)
        logger.info("[RESUME] Resumed - recording active")

    def _toggle_pause(self):
        """一時停止/再開をトグル"""
        if self._paused:
            self._resume()
        else:
            self._pause()

    def _request_quit(self):
        """Request quit"""
        logger.info("[EXIT] Shutting down...")
        self._running = False
        if self._tray_icon:
            self._tray_icon.stop()

    def _is_device_selected(self, device_index: int) -> bool:
        """Check if device is currently selected"""
        return self._current_device_index == device_index

    def _create_device_menu_item(self, device_index: int, device_name: str):
        """Create a menu item for audio device"""
        def on_click():
            self._change_audio_device(device_index, device_name)

        return pystray.MenuItem(
            f"{'* ' if self._is_device_selected(device_index) else '  '}{device_name}",
            on_click,
            checked=lambda item, idx=device_index: self._is_device_selected(idx)
        )

    def _create_tray_menu(self):
        """Create system tray menu"""
        # Get current device name
        current_device_name = "Default"
        for idx, name in self._audio_devices:
            if idx == self._current_device_index:
                current_device_name = name
                break

        # Create device submenu items
        device_items = []
        for idx, name in self._audio_devices:
            device_items.append(self._create_device_menu_item(idx, name))

        return pystray.Menu(
            pystray.MenuItem(
                "Whisper Voice Input",
                None,
                enabled=False
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                f"Device: {current_device_name[:25]}",
                pystray.Menu(*device_items) if device_items else None,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                f"Pause/Resume: {self.config.hotkey.push_to_talk_key} x2",
                None,
                enabled=False
            ),
            pystray.MenuItem(
                f"Quit: {self.config.hotkey.quit_key}",
                None,
                enabled=False
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Exit",
                lambda: self._request_quit()
            ),
        )

    def _run_tray(self):
        """Run system tray icon"""
        self._load_icons()

        self._tray_icon = pystray.Icon(
            "whisper",
            self._icon_recording,  # 起動時は録音中
            "Whisper - Recording...",
            menu=self._create_tray_menu()
        )

        # Run tray icon (blocking)
        self._tray_icon.run()

    def run(self):
        """Run application"""
        self._setup_logging()

        print("=" * 50)
        print("Whisper Voice Input App")
        print("=" * 50)
        print()
        print("[*] Initializing...")

        # Get audio devices
        self._audio_devices = get_input_devices()
        logger.info(f"Found {len(self._audio_devices)} audio input devices")

        # Initialize components
        self._initialize_components()

        # Load model & warm up
        print("[*] Loading Whisper model...")
        self._transcriber.load_model()
        print("[*] Warming up model...")
        warm_up_model(self._transcriber._model, self.config.whisper)

        # Start components
        self._recorder.start()
        self._transcriber.start()
        self._text_handler.start()
        self._overlay.start()  # Start overlay indicator

        # 起動時は録音を自動的にアクティブに（常時ON）
        self._recorder.activate()
        self._overlay.show()

        # Setup hotkeys
        self._setup_hotkeys()

        print()
        print("[READY] ● 動作中")
        print()
        print(f"  * {self.config.hotkey.push_to_talk_key} x2: 一時停止/再開 (ダブルタップ)")
        print(f"  * {self.config.hotkey.quit_key}: 終了")
        print()
        print("-" * 50)

        # Run tray icon (blocking - runs on main thread)
        self._running = True
        try:
            self._run_tray()
        except KeyboardInterrupt:
            print("\n[EXIT] Ctrl+C pressed...")
        finally:
            self._shutdown()

    def _shutdown(self):
        """Shutdown"""
        print("[*] Shutting down...")

        # Stop tray
        if self._tray_icon:
            try:
                self._tray_icon.stop()
            except:
                pass

        # Stop components
        if self._recorder:
            self._recorder.deactivate()
            self._recorder.stop()
        if self._transcriber:
            self._transcriber.stop()
        if self._text_handler:
            self._text_handler.stop()
        if self._overlay:
            self._overlay.stop()

        # Unhook hotkeys
        keyboard.unhook_all()

        print("[OK] Done")
