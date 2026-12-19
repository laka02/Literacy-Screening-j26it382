
import json
import csv
from pathlib import Path

INPUT_DIR = Path(
    r"D:\Research\Reading_Fluency\pipeline\transcripts_faster_medium_int8"
)

OUTPUT_FILE = INPUT_DIR / "transcript_validation.csv"

rows = []

for json_file in sorted(INPUT_DIR.glob("*.json")):
    with open(json_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    filename = data.get("file", json_file.stem + ".wav")
    parts = Path(filename).stem.split("_")

    student_id = parts[0] if len(parts) > 0 else ""
    grade = parts[1] if len(parts) > 1 else ""
    passage_id = parts[2] if len(parts) > 2 else ""

    rows.append({
        "File": filename,
        "Student_ID": student_id,
        "Grade": grade,
        "Passage_ID": passage_id,
        "ASR_Transcript": data.get("text", ""),
        "Verified_Transcript": "",
        "ASR_Error_Notes": "",
        "Validation_Status": "Pending"
    })

fieldnames = [
    "File",
    "Student_ID",
    "Grade",
    "Passage_ID",
    "ASR_Transcript",
    "Verified_Transcript",
    "ASR_Error_Notes",
    "Validation_Status"
]

with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print("Validation sheet created successfully!")
print("Total recordings:", len(rows))
print("Saved to:", OUTPUT_FILE)
