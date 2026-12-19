
import json
import sys
import time
from pathlib import Path
from faster_whisper import WhisperModel

# Input audio folder
AUDIO_DIR = Path(
    r"D:\Research\Reading_Fluency\04_Standardized_WAV"
)

# Separate output folder for Faster-Whisper
OUT_DIR = Path(
    r"D:\Research\Reading_Fluency\pipeline\transcripts_faster_medium_int8"
)

OUT_DIR.mkdir(parents=True, exist_ok=True)

LIMIT = int(sys.argv[1]) if len(sys.argv) > 1 else None

# Load Faster-Whisper Medium INT8
print("Loading Faster-Whisper Medium INT8...", flush=True)

model = WhisperModel(
    "medium",
    device="cpu",
    compute_type="int8",
    cpu_threads=4
)

files = sorted(AUDIO_DIR.glob("*.wav"))

if LIMIT is not None:
    files = files[:LIMIT]

print(f"Total recordings: {len(files)}", flush=True)

for i, f in enumerate(files, 1):

    out = OUT_DIR / (f.stem + ".json")

    if out.exists():
        print(f"[{i}/{len(files)}] SKIPPED: {f.name}", flush=True)
        continue

    print(f"[{i}/{len(files)}] Processing: {f.name}", flush=True)

    start_time = time.time()

    segments, info = model.transcribe(
        str(f),
        language="en",
        beam_size=5,
        word_timestamps=True,
        condition_on_previous_text=False
    )

    text_parts = []
    words = []

    for segment in segments:
        text_parts.append(segment.text)

        if segment.words:
            for w in segment.words:
                words.append({
                    "word": w.word.strip(),
                    "start": w.start,
                    "end": w.end
                })

    transcript = " ".join(text_parts).strip()

    result = {
        "file": f.name,
        "text": transcript,
        "words": words
    }

    out.write_text(
        json.dumps(result, ensure_ascii=False),
        encoding="utf-8"
    )

    elapsed = round(time.time() - start_time, 2)

    print(
        f"[{i}/{len(files)}] DONE: {f.name} | "
        f"Words: {len(words)} | Time: {elapsed}s",
        flush=True
    )

print("\nAll recordings processed!", flush=True)
