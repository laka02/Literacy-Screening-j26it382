
import json
import re
from pathlib import Path

import pandas as pd


# ============================================================
# PATH CONFIGURATION
# ============================================================

BASE = Path(r"D:\Research\Reading_Fluency")

# Faster-Whisper JSON output folder
TR = BASE / "pipeline" / "transcripts_faster_medium_int8"

# Reference passages folder
PASS = BASE / "pipeline" / "passages"

# Existing teacher quality-check Excel file
XLSX = BASE / "06_Quality_Check_completed.xlsx"

# Output CSV (new file - old files will not be overwritten)
OUTPUT = BASE / "pipeline" / "features_faster_medium_int8.csv"


# ============================================================
# SETTINGS
# ============================================================

PASSAGES = ["P1"]

PAUSE_MIN = 0.30
LONG_PAUSE = 1.0


# ============================================================
# TEXT NORMALIZATION
# ============================================================

def norm(t):
    t = str(t).lower().replace("’", "'")
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


# ============================================================
# WINDOW ALIGNMENT
# ============================================================

def window_align(ref, hyp):
    """
    Align the whole reference to the best-matching
    stretch of the hypothesis.

    Extra words before/after the matching stretch
    are ignored.
    """

    n, m = len(ref), len(hyp)

    D = [[0] * (m + 1) for _ in range(n + 1)]

    for i in range(1, n + 1):
        D[i][0] = i

    for i in range(1, n + 1):
        for j in range(1, m + 1):

            cost = 0 if ref[i - 1] == hyp[j - 1] else 1

            D[i][j] = min(
                D[i - 1][j - 1] + cost,
                D[i - 1][j] + 1,
                D[i][j - 1] + 1
            )

    end = min(range(m + 1), key=lambda j: D[n][j])

    i, j = n, end

    hits = 0
    sub = 0
    dele = 0
    ins = 0

    while i > 0:

        cost = (
            0 if (j > 0 and ref[i - 1] == hyp[j - 1])
            else 1
        )

        if j > 0 and D[i][j] == D[i - 1][j - 1] + cost:

            if cost == 0:
                hits += 1
            else:
                sub += 1

            i -= 1
            j -= 1

        elif D[i][j] == D[i - 1][j] + 1:

            dele += 1
            i -= 1

        else:

            ins += 1
            j -= 1

    return hits, sub, dele, ins, j, end


# ============================================================
# LOAD REFERENCE PASSAGES
# ============================================================

refs = {}

for p in PASSAGES:

    passage_file = PASS / f"{p}.txt"

    if not passage_file.exists():
        raise FileNotFoundError(
            f"Reference passage not found: {passage_file}"
        )

    refs[p] = norm(
        passage_file.read_text(encoding="utf-8")
    ).split()


# ============================================================
# LOAD EXISTING TEACHER DATA
# ============================================================

meta = pd.read_excel(
    XLSX,
    sheet_name="Quality_Check"
)

required_columns = [
    "Audio_File",
    "Student_ID",
    "Passage_ID",
    "Teacher_Score",
    "Teacher_Label"
]

missing_columns = [
    col for col in required_columns
    if col not in meta.columns
]

if missing_columns:
    raise ValueError(
        f"Missing Excel columns: {missing_columns}"
    )

meta = meta[
    meta["Audio_File"].notna()
    & meta["Passage_ID"].isin(PASSAGES)
].copy()

meta["Audio_File"] = (
    meta["Audio_File"].astype(str).str.strip()
)

meta["Audio_Stem"] = meta["Audio_File"].apply(
    lambda x: Path(x).stem
)

if meta["Audio_Stem"].duplicated().any():

    duplicates = meta.loc[
        meta["Audio_Stem"].duplicated(keep=False),
        "Audio_File"
    ].tolist()

    raise ValueError(
        f"Duplicate audio filenames in Excel: {duplicates}"
    )


# ============================================================
# CHECK FASTER-WHISPER FILES
# ============================================================

if not TR.exists():
    raise FileNotFoundError(
        f"Faster-Whisper folder not found: {TR}"
    )

json_files = {
    p.stem: p
    for p in TR.glob("*.json")
}

excel_stems = set(meta["Audio_Stem"])

json_stems = set(json_files)

matched = excel_stems & json_stems

print("\n========== FILE MATCH REPORT ==========")
print("Excel records:", len(meta))
print("JSON files:", len(json_files))
print("Matched files:", len(matched))
print("Excel only:", len(excel_stems - json_stems))
print("JSON only:", len(json_stems - excel_stems))


# ============================================================
# FEATURE EXTRACTION
# ============================================================

rows = []
errors = []
missing_transcripts = []

for _, m in meta.iterrows():

    stem = m["Audio_Stem"]

    jf = json_files.get(stem)

    if jf is None:

        missing_transcripts.append(stem)
        continue

    try:

        d = json.loads(
            jf.read_text(encoding="utf-8")
        )

        if "words" not in d:
            raise ValueError(
                "JSON does not contain 'words' field"
            )

        words = []

        for w in d["words"]:

            start = float(w["start"])
            end = float(w["end"])

            for tok in norm(w["word"]).split():

                words.append((tok, start, end))

        ref = refs[m["Passage_ID"]]

        N = len(ref)

        if words:

            hits, sub, dele, ins, s, e = window_align(
                ref,
                [w[0] for w in words]
            )

        else:

            hits, sub, dele, ins = 0, 0, N, 0
            s, e = 0, 0

        win = words[s:e]

        if len(win) > 1:

            dur = win[-1][2] - win[0][1]

            gaps = [
                win[i + 1][1] - win[i][2]
                for i in range(len(win) - 1)
            ]

        else:

            dur = 0.0
            gaps = []

        pauses = [
            g for g in gaps
            if g >= PAUSE_MIN
        ]

        mins = dur / 60 if dur > 0 else None

        rows.append({

            "Audio_File": m["Audio_File"],
            "Student_ID": m["Student_ID"],
            "Passage_ID": m["Passage_ID"],

            "ref_words": N,
            "window_words": len(win),
            "extra_words": len(words) - len(win),

            "wpm": len(win) / mins if mins else 0,
            "wcpm": hits / mins if mins else 0,

            "accuracy": hits / N if N else 0,
            "skip_rate": dele / N if N else 0,
            "sub_rate": sub / N if N else 0,
            "ins_rate": ins / N if N else 0,

            "pause_count": len(pauses),

            "avg_pause": (
                sum(pauses) / len(pauses)
                if pauses else 0
            ),

            "total_pause": sum(pauses),

            "long_pauses": sum(
                g >= LONG_PAUSE for g in gaps
            ),

            "duration": dur,

            # Reuse existing teacher annotations
            "Teacher_Score": m["Teacher_Score"],
            "Teacher_Label": m["Teacher_Label"],

        })

    except Exception as ex:

        errors.append({
            "Audio_File": m["Audio_File"],
            "Error": str(ex)
        })


# ============================================================
# SAVE NEW FEATURE DATASET
# ============================================================

df = pd.DataFrame(rows)

if df.empty:
    raise RuntimeError(
        "No feature records were generated. "
        "Check the JSON files and reference passages."
    )

# Prevent accidental overwrite
if OUTPUT.exists():
    raise FileExistsError(
        f"Output already exists: {OUTPUT}\n"
        "Rename or back up the existing output before running again."
    )

df.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)


# ============================================================
# FINAL REPORT
# ============================================================

print("\n========== FEATURE EXTRACTION REPORT ==========")

print("Successfully processed:", len(df))
print("Missing transcripts:", len(missing_transcripts))
print("Processing errors:", len(errors))

print("\nDataset shape:")
print(df.shape)

print("\nTeacher label distribution:")
print(df["Teacher_Label"].value_counts(dropna=False))

print("\nMissing teacher scores:")
print(df["Teacher_Score"].isna().sum())

print("\nMissing teacher labels:")
print(df["Teacher_Label"].isna().sum())

print("\nFeature statistics:")
print(
    df.describe().T[["mean", "min", "max"]]
)

if missing_transcripts:
    print("\nMissing transcript files:")
    print(missing_transcripts)

if errors:
    print("\nProcessing errors:")
    for item in errors:
        print(item)

print("\nOutput saved to:")
print(OUTPUT)

print("\n========== COMPLETED ==========")
