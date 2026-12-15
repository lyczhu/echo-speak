import io
import math
import struct
import wave


def build_wav(sample_rate: int, seconds: float, freq: int) -> bytes:
    frames = int(sample_rate * seconds)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(
            b"".join(
                struct.pack("<h", int(math.sin(2 * math.pi * freq * i / sample_rate) * 12000))
                for i in range(frames)
            )
        )
    return buf.getvalue()
