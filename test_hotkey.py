import keyboard
import time

print("Hotkey test - Press right ctrl")
print("-" * 40)

def on_press():
    print("[PRESS] Right Ctrl pressed!")

def on_release():
    print("[RELEASE] Right Ctrl released!")

keyboard.on_press_key("right ctrl", lambda _: on_press())
keyboard.on_release_key("right ctrl", lambda _: on_release())

print("Waiting for right ctrl... (Ctrl+C to exit)")

try:
    while True:
        time.sleep(0.1)
except KeyboardInterrupt:
    print("Exit")
