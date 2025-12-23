# -*- coding: utf-8 -*-
"""
Text Input モジュール
認識されたテキストをアクティブウィンドウに入力します。
Google日本語入力などのIME使用時も正しく動作するよう、
IMEを一時的にオフにして貼り付けを行います。
"""

import threading
import queue
import logging
import time
import ctypes
from typing import Optional

import pyperclip
import pyautogui

logger = logging.getLogger(__name__)

# Windows API定数
WM_IME_CONTROL = 0x0283
IMC_GETOPENSTATUS = 0x0005
IMC_SETOPENSTATUS = 0x0006

# Windows API関数
user32 = ctypes.windll.user32
imm32 = ctypes.windll.imm32
kernel32 = ctypes.windll.kernel32


def is_console_window() -> bool:
    """
    現在のフォアグラウンドウィンドウがコンソール(PowerShell/cmd)かどうか判定

    Returns:
        True: コンソールウィンドウ
    """
    try:
        hwnd = user32.GetForegroundWindow()
        # ウィンドウのクラス名を取得
        class_name = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_name, 256)
        class_name_str = class_name.value

        # コンソール系のクラス名
        console_classes = [
            "ConsoleWindowClass",      # 従来のcmd.exe
            "CASCADIA_HOSTING_WINDOW_CLASS",  # Windows Terminal
            "PseudoConsoleWindow",     # 新しいコンソール
        ]

        return class_name_str in console_classes
    except Exception as e:
        logger.debug(f"Failed to check console window: {e}")
        return False


def send_unicode_string(text: str):
    """
    コンソールに文字列を送信
    WriteConsoleInput APIを使用
    """
    import ctypes
    from ctypes import wintypes

    # コンソール入力ハンドルを取得
    STD_INPUT_HANDLE = -10
    kernel32 = ctypes.windll.kernel32

    KEY_EVENT = 0x0001

    class KEY_EVENT_RECORD(ctypes.Structure):
        _fields_ = [
            ("bKeyDown", wintypes.BOOL),
            ("wRepeatCount", wintypes.WORD),
            ("wVirtualKeyCode", wintypes.WORD),
            ("wVirtualScanCode", wintypes.WORD),
            ("uChar", wintypes.WCHAR),
            ("dwControlKeyState", wintypes.DWORD),
        ]

    class INPUT_RECORD(ctypes.Structure):
        class _EVENT(ctypes.Union):
            _fields_ = [("KeyEvent", KEY_EVENT_RECORD)]
        _anonymous_ = ("Event",)
        _fields_ = [
            ("EventType", wintypes.WORD),
            ("Event", _EVENT),
        ]

    h_console = kernel32.GetStdHandle(STD_INPUT_HANDLE)

    # コンソールが使えない場合はSendInputにフォールバック
    if h_console == -1 or h_console == 0:
        _send_unicode_via_sendinput(text)
        return

    records = []
    for char in text:
        # Key down
        rec_down = INPUT_RECORD()
        rec_down.EventType = KEY_EVENT
        rec_down.KeyEvent.bKeyDown = True
        rec_down.KeyEvent.wRepeatCount = 1
        rec_down.KeyEvent.wVirtualKeyCode = 0
        rec_down.KeyEvent.wVirtualScanCode = 0
        rec_down.KeyEvent.uChar = char
        rec_down.KeyEvent.dwControlKeyState = 0
        records.append(rec_down)

        # Key up
        rec_up = INPUT_RECORD()
        rec_up.EventType = KEY_EVENT
        rec_up.KeyEvent.bKeyDown = False
        rec_up.KeyEvent.wRepeatCount = 1
        rec_up.KeyEvent.wVirtualKeyCode = 0
        rec_up.KeyEvent.wVirtualScanCode = 0
        rec_up.KeyEvent.uChar = char
        rec_up.KeyEvent.dwControlKeyState = 0
        records.append(rec_up)

    # 配列に変換して送信
    arr = (INPUT_RECORD * len(records))(*records)
    written = wintypes.DWORD()
    result = kernel32.WriteConsoleInputW(h_console, arr, len(records), ctypes.byref(written))

    if not result:
        logger.debug("WriteConsoleInputW failed, falling back to SendInput")
        _send_unicode_via_sendinput(text)


def _send_unicode_via_sendinput(text: str):
    """
    SendInput APIを使ってUnicode文字列を送信（フォールバック用）
    """
    import ctypes
    from ctypes import wintypes

    INPUT_KEYBOARD = 1
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class INPUT(ctypes.Structure):
        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT)]
        _anonymous_ = ("_input",)
        _fields_ = [
            ("type", wintypes.DWORD),
            ("_input", _INPUT_UNION),
        ]

    SendInput = ctypes.windll.user32.SendInput
    SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    SendInput.restype = wintypes.UINT

    for char in text:
        inp_down = INPUT(type=INPUT_KEYBOARD)
        inp_down.ki.wVk = 0
        inp_down.ki.wScan = ord(char)
        inp_down.ki.dwFlags = KEYEVENTF_UNICODE
        inp_down.ki.time = 0
        inp_down.ki.dwExtraInfo = None

        inp_up = INPUT(type=INPUT_KEYBOARD)
        inp_up.ki.wVk = 0
        inp_up.ki.wScan = ord(char)
        inp_up.ki.dwFlags = KEYEVENTF_UNICODE | KEYEVENTF_KEYUP
        inp_up.ki.time = 0
        inp_up.ki.dwExtraInfo = None

        SendInput(1, ctypes.byref(inp_down), ctypes.sizeof(INPUT))
        SendInput(1, ctypes.byref(inp_up), ctypes.sizeof(INPUT))

# PyAutoGUIの設定
pyautogui.FAILSAFE = True  # 画面隅でマウスを動かすと停止
pyautogui.PAUSE = 0.05  # コマンド間の待機時間


def _send_paste_hotkey(use_shift: bool = False):
    """
    SendInput APIを使ってCtrl+V（またはCtrl+Shift+V）を送信
    pyautoguiより確実に動作する

    Args:
        use_shift: True=Ctrl+Shift+V, False=Ctrl+V
    """
    from ctypes import wintypes

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002

    VK_CONTROL = 0x11
    VK_SHIFT = 0x10
    VK_V = 0x56

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong)),
        ]

    class INPUT(ctypes.Structure):
        class _INPUT_UNION(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT)]
        _anonymous_ = ("_input",)
        _fields_ = [
            ("type", wintypes.DWORD),
            ("_input", _INPUT_UNION),
        ]

    SendInput = ctypes.windll.user32.SendInput
    SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    SendInput.restype = wintypes.UINT

    def make_input(vk: int, key_up: bool = False) -> INPUT:
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.ki.wVk = vk
        inp.ki.wScan = 0
        inp.ki.dwFlags = KEYEVENTF_KEYUP if key_up else 0
        inp.ki.time = 0
        inp.ki.dwExtraInfo = None
        return inp

    inputs = []

    # キーを押す
    inputs.append(make_input(VK_CONTROL, key_up=False))
    if use_shift:
        inputs.append(make_input(VK_SHIFT, key_up=False))
    inputs.append(make_input(VK_V, key_up=False))

    # キーを離す（逆順）
    inputs.append(make_input(VK_V, key_up=True))
    if use_shift:
        inputs.append(make_input(VK_SHIFT, key_up=True))
    inputs.append(make_input(VK_CONTROL, key_up=True))

    # 送信
    arr = (INPUT * len(inputs))(*inputs)
    SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def get_ime_status() -> bool:
    """
    現在のIME状態を取得

    Returns:
        True: IMEオン, False: IMEオフ
    """
    try:
        hwnd = user32.GetForegroundWindow()
        himc = imm32.ImmGetContext(hwnd)
        if himc:
            status = imm32.ImmGetOpenStatus(himc)
            imm32.ImmReleaseContext(hwnd, himc)
            return bool(status)
    except Exception as e:
        logger.debug(f"Failed to get IME status: {e}")
    return False


def set_ime_status(enable: bool):
    """
    IMEの状態を設定

    Args:
        enable: True=オン, False=オフ
    """
    try:
        hwnd = user32.GetForegroundWindow()
        himc = imm32.ImmGetContext(hwnd)
        if himc:
            imm32.ImmSetOpenStatus(himc, int(enable))
            imm32.ImmReleaseContext(hwnd, himc)
    except Exception as e:
        logger.debug(f"Failed to set IME status: {e}")


class IMEContext:
    """
    IME状態を一時的に変更するコンテキストマネージャ
    with文を抜けると元の状態に復元される
    """

    def __init__(self, disable: bool = True):
        """
        Args:
            disable: True=IMEをオフにする
        """
        self.disable = disable
        self.original_status = False

    def __enter__(self):
        self.original_status = get_ime_status()
        if self.disable and self.original_status:
            set_ime_status(False)
            time.sleep(0.02)  # IME切り替え待機
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.disable and self.original_status:
            time.sleep(0.02)
            set_ime_status(True)
        return False


class TextInputHandler:
    """
    テキスト入力ハンドラ
    クリップボード経由でテキストを入力します。
    """

    def __init__(
        self,
        input_queue: queue.Queue,
        paste_delay: float = 0.05,
    ):
        """
        Args:
            input_queue: テキストを受け取るキュー
            paste_delay: 貼り付け前の待機時間 (秒)
        """
        self.input_queue = input_queue
        self.paste_delay = paste_delay

        # スレッド制御
        self._thread: Optional[threading.Thread] = None
        self._running = False

        # クリップボードのバックアップ用
        self._clipboard_backup: Optional[str] = None

    def start(self):
        """入力スレッドを開始"""
        if self._running:
            return

        self._running = True
        self._thread = threading.Thread(target=self._input_loop, daemon=True)
        self._thread.start()
        logger.info("Text input handler started")

    def stop(self):
        """入力スレッドを停止"""
        self._running = False
        # キューにNoneを送信してブロックを解除
        self.input_queue.put(None)
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        logger.info("Text input handler stopped")

    def _input_loop(self):
        """入力ループ (別スレッドで実行)"""
        while self._running:
            try:
                # キューからテキストを取得 (ブロッキング)
                text = self.input_queue.get(timeout=1.0)
            except queue.Empty:
                continue

            # 終了シグナル
            if text is None:
                break

            try:
                self._paste_text(text)
            except Exception as e:
                logger.error(f"Text input error: {e}")

    def _paste_text(self, text: str):
        """
        テキストをクリップボード経由で貼り付け
        Google日本語入力などのIME使用時は、一時的にIMEをオフにする

        Args:
            text: 入力するテキスト
        """
        if not text:
            return

        try:
            # 現在のクリップボードを保存
            try:
                self._clipboard_backup = pyperclip.paste()
            except Exception:
                self._clipboard_backup = None

            # テキストをクリップボードにコピー
            pyperclip.copy(text)

            # 少し待機 (クリップボードの更新を待つ)
            time.sleep(self.paste_delay)

            # IMEを一時的にオフにして貼り付け
            with IMEContext(disable=True):
                if is_console_window():
                    # コンソール(Windows Terminal等)はCtrl+Shift+Vで貼り付け
                    pyautogui.hotkey('ctrl', 'shift', 'v')
                else:
                    # GUIアプリはCtrl+V
                    pyautogui.hotkey('ctrl', 'v')
                time.sleep(0.05)

            logger.debug(f"Pasted text: {text[:50]}...")

        finally:
            # クリップボードを復元 (少し待ってから)
            if self._clipboard_backup is not None:
                time.sleep(0.1)
                try:
                    pyperclip.copy(self._clipboard_backup)
                except Exception:
                    pass

    def paste_immediate(self, text: str):
        """
        即座にテキストを貼り付け (キューを経由しない)

        Args:
            text: 入力するテキスト
        """
        self._paste_text(text)
