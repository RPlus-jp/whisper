# -*- coding: utf-8 -*-
"""テキスト入力のテスト"""
import time
import ctypes
from ctypes import wintypes
import pyperclip

def send_paste_hotkey():
    """SendInput APIでCtrl+Vを送信"""
    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002

    VK_CONTROL = 0x11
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

    def make_input(vk, key_up=False):
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.ki.wVk = vk
        inp.ki.wScan = 0
        inp.ki.dwFlags = KEYEVENTF_KEYUP if key_up else 0
        inp.ki.time = 0
        inp.ki.dwExtraInfo = None
        return inp

    inputs = [
        make_input(VK_CONTROL, False),
        make_input(VK_V, False),
        make_input(VK_V, True),
        make_input(VK_CONTROL, True),
    ]

    arr = (INPUT * len(inputs))(*inputs)
    result = SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    print(f"SendInput result: {result} (expected: {len(inputs)})")
    return result

print("5秒後にCtrl+Vを送信します。")
print("メモ帳などのテキストエディタを開いてフォーカスしてください。")
print()

for i in range(5, 0, -1):
    print(f"{i}...")
    time.sleep(1)

# クリップボードにテスト文字列をコピー
test_text = "テスト入力123"
pyperclip.copy(test_text)
print(f"クリップボードに '{test_text}' をコピーしました")

time.sleep(0.1)
print("Ctrl+V送信中...")
send_paste_hotkey()
print("完了")

input("\nEnterキーで終了...")
