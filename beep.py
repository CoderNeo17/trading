import threading
import os

def beep(freq=2000, duration=300):
    threading.Thread(
        target=lambda: os.system(
            f"play -nq -t alsa synth {duration} sine {freq}"
        )
    ).start()