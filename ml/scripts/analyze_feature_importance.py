
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.ensemble import ExtraTreesClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedGroupKFold

warnings.filterwarnings("ignore")

# --------------------------------------------------
# 1. PATHS AND SETTINGS
# --------------------------------------------------

BASE = Path(r"D:\Research\Reading_Fluency\pipeline")

DATA_FILE = BASE / "train_faster_medium_int8.csv"

OUTPUT = BASE / "feature_importance_analysis"
OUTPUT.mkdir(parents=True, exist_ok=True)

FEATURES = [
    "ref_words",
    "window_words",
    "extra_words",
    "wpm",
    "wcpm",
    "accuracy",
    "skip_rate",
    "sub_rate",
    "ins_rate",
    "pause_count",
    "avg_pause",
    "total_pause",
    "long_pauses",
    "duration"
]

LABELS = ["Low", "Medium", "High"]

LABEL_MAP = {
    label: index
    for index, label in enumerate(LABELS)
}

# --------------------------------------------------
# 2. LOAD DATA
# --------------------------------------------------

print("\nLoading training dataset...")

df = pd.read_csv(DATA_FILE)

required = FEATURES + [
    "Student_ID",
    "School_ID",
    "Teacher_Label"
]

missing = [
    col for col in required
    if col not in df.columns
]

if missing:
    raise ValueError(f"Missing columns: {missing}")

df = df[
    df["Teacher_Label"].isin(LABELS)
].dropna(subset=required).reset_index(drop=True)

X = df[FEATURES].astype(float)

y = df["Teacher_Label"].map(LABEL_MAP).astype(int)

groups = (
    df["School_ID"].astype(str)
    + "_"
    + df["Student_ID"].astype(str)
)

print("Training rows:", len(df))
print("Features:", len(FEATURES))
print("Unique groups:", groups.nunique())

# --------------------------------------------------
# 3. DEFINE EXTRA TREES MODEL
# --------------------------------------------------

model = ExtraTreesClassifier(
    n_estimators=300,
    max_depth=5,
    min_samples_leaf=3,
    class_weight="balanced",
    random_state=42,
    n_jobs=-1
)

# --------------------------------------------------
# 4. GROUP CROSS-VALIDATION
# --------------------------------------------------

cv = StratifiedGroupKFold(
    n_splits=5,
    shuffle=True,
    random_state=42
)

fold_importances = []

for fold, (train_idx, val_idx) in enumerate(
    cv.split(X, y, groups), start=1
):

    print("\n" + "=" * 50)
    print("FOLD:", fold)
    print("=" * 50)

    train_groups = set(groups.iloc[train_idx])
    val_groups = set(groups.iloc[val_idx])

    overlap = train_groups.intersection(val_groups)

    if overlap:
        raise ValueError(
            f"Group leakage detected in fold {fold}"
        )

    X_train = X.iloc[train_idx]
    X_val = X.iloc[val_idx]

    y_train = y.iloc[train_idx]
    y_val = y.iloc[val_idx]

    current_model = ExtraTreesClassifier(
        n_estimators=300,
        max_depth=5,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    )

    current_model.fit(X_train, y_train)

    predictions = current_model.predict(X_val)

    macro_f1 = f1_score(
        y_val,
        predictions,
        average="macro",
        zero_division=0
    )

    print("Train rows:", len(train_idx))
    print("Validation rows:", len(val_idx))
    print("Group overlap:", len(overlap))
    print(f"Validation Macro F1: {macro_f1:.3f}")

    # Permutation importance on validation data
    result = permutation_importance(
        current_model,
        X_val,
        y_val,
        scoring="f1_macro",
        n_repeats=20,
        random_state=42,
        n_jobs=-1
    )

    fold_df = pd.DataFrame({
        "Feature": FEATURES,
        "Importance_Mean": result.importances_mean,
        "Importance_SD": result.importances_std,
        "Fold": fold
    })

    fold_importances.append(fold_df)

# --------------------------------------------------
# 5. COMBINE FOLD RESULTS
# --------------------------------------------------

all_importances = pd.concat(
    fold_importances,
    ignore_index=True
)

all_importances.to_csv(
    OUTPUT / "per_fold_feature_importance.csv",
    index=False
)

summary = (
    all_importances.groupby("Feature")
    .agg(
        Importance_Mean=("Importance_Mean", "mean"),
        Importance_SD=("Importance_Mean", "std"),
        Repeat_SD_Mean=("Importance_SD", "mean")
    )
    .reset_index()
)

summary["Importance_SD"] = (
    summary["Importance_SD"].fillna(0)
)

summary = summary.sort_values(
    "Importance_Mean",
    ascending=False
).reset_index(drop=True)

summary.to_csv(
    OUTPUT / "feature_importance_summary.csv",
    index=False
)

# --------------------------------------------------
# 6. DISPLAY RESULTS
# --------------------------------------------------

print("\n" + "=" * 60)
print("FEATURE IMPORTANCE SUMMARY")
print("=" * 60)

print(
    summary.round(5).to_string(index=False)
)

# --------------------------------------------------
# 7. CREATE CHART
# --------------------------------------------------

plot_df = summary.sort_values(
    "Importance_Mean",
    ascending=True
)

fig, ax = plt.subplots(figsize=(10, 7))

ax.barh(
    plot_df["Feature"],
    plot_df["Importance_Mean"],
    xerr=plot_df["Importance_SD"],
    capsize=3
)

ax.axvline(0, linewidth=1)

ax.set_xlabel(
    "Mean decrease in validation Macro F1"
)

ax.set_title(
    "Extra Trees - Permutation Feature Importance"
)

plt.tight_layout()

plt.savefig(
    OUTPUT / "feature_importance.png",
    dpi=300
)

plt.close()

# --------------------------------------------------
# 8. FINISH
# --------------------------------------------------

print("\nAnalysis completed.")

print("\nSaved files:")
for file in sorted(OUTPUT.iterdir()):
    print("-", file.name)

print("\nOutput folder:")
print(OUTPUT)
