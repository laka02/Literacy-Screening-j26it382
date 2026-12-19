
from faster_whisper import WhisperModel
from pathlib import Path
import time

audio = Path(
    r"D:\Research\Reading_Fluency\04_Standardized_WAV\S001_G4_P1_S2.wav"
)

if not audio.exists():
    raise FileNotFoundError(f"Audio file not found: {audio}")

print("Loading Faster-Whisper Medium INT8...")

model = WhisperModel(
    "medium",
    device="cpu",
    compute_type="int8",
    cpu_threads=4
)

print("Transcribing audio...")
start = time.time()

segments, info = model.transcribe(
    str(audio),
    language="en",
    beam_size=5,
    word_timestamps=True,
    condition_on_previous_text=False
)

text = " ".join(segment.text for segment in segments)

print("\nTranscript:", text)
print("Processing time:", round(time.time() - start, 2), "seconds")
