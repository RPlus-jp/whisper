import keyboard

print("Press any key to see its name (Ctrl+C to exit)")
print("-" * 40)

def on_key(event):
    print(f"Key: {event.name}, Scan code: {event.scan_code}, Event: {event.event_type}")

keyboard.hook(on_key)
keyboard.wait()
