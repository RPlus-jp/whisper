import pyaudio
import numpy as np
import sys

DEVICE_INDEX = 6  # Yeti X
SAMPLE_RATE = 16000
CHUNK = 480

def main():
    p = pyaudio.PyAudio()

    # Show device info
    info = p.get_device_info_by_index(DEVICE_INDEX)
    print(f"Device: {info['name']}")
    print(f"Sample Rate: {SAMPLE_RATE}")
    print("-" * 50)
    print("Speak into microphone. Press Ctrl+C to exit.")
    print("-" * 50)

    stream = p.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=SAMPLE_RATE,
        input=True,
        input_device_index=DEVICE_INDEX,
        frames_per_buffer=CHUNK,
    )

    try:
        while True:
            data = stream.read(CHUNK, exception_on_overflow=False)
            audio = np.frombuffer(data, dtype=np.int16)

            # Calculate volume level
            volume = np.abs(audio).mean()
            max_vol = np.abs(audio).max()

            # Visual bar
            bar_len = int(volume / 500)
            bar = "#" * min(bar_len, 50)

            print(f"\rVolume: {volume:6.0f} | Max: {max_vol:5d} | {bar:<50}", end="")
            sys.stdout.flush()

    except KeyboardInterrupt:
        print("\nExit")
    finally:
        stream.stop_stream()
        stream.close()
        p.terminate()

if __name__ == "__main__":
    main()
