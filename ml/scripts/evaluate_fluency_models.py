
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from sklearn.base import clone
from sklearn.ensemble import RandomForestClassifier, ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    classification_report,
    confusion_matrix
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from xgboost import XGBClassifier

warnings.filterwarnings("ignore")

# --------------------------------------------------
# 1. PATHS AND SETTINGS
# --------------------------------------------------

BASE = Path(r"D:\Research\Reading_Fluency\pipeline")

DATA_FILE = BASE / "train_faster_medium_int8.csv"

OUTPUT = BASE / "evaluation_faster_medium_int8"
OUTPUT.mkdir(parents=True, exist_ok=True)

LABELS = ["Low", "Medium", "High"]
LABEL_MAP = {label: index for index, label in enumerate(LABELS)}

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

# --------------------------------------------------
# 2. LOAD DATA
# --------------------------------------------------

print("\nLoading training dataset...")

df = pd.read_csv(DATA_FILE)

required_columns = (
    FEATURES
    + ["Student_ID", "School_ID", "Teacher_Label"]
)

missing = [
    col for col in required_columns
    if col not in df.columns
]

if missing:
    raise ValueError(f"Missing columns: {missing}")

df = df[
    df["Teacher_Label"].isin(LABELS)
].copy()

df = df.dropna(
    subset=FEATURES + [
        "Student_ID",
        "School_ID",
        "Teacher_Label"
    ]
).reset_index(drop=True)

X = df[FEATURES].astype(float)

y = df["Teacher_Label"].map(LABEL_MAP).astype(int)

groups = (
    df["School_ID"].astype(str)
    + "_"
    + df["Student_ID"].astype(str)
)

print("Dataset rows:", len(df))
print("Unique student-school groups:", groups.nunique())
print("\nClass distribution:")
print(df["Teacher_Label"].value_counts())

# --------------------------------------------------
# 3. DEFINE MODELS
# --------------------------------------------------

models = {
    "Logistic Regression": make_pipeline(
        StandardScaler(),
        LogisticRegression(
            max_iter=2000,
            class_weight="balanced",
            random_state=42
        )
    ),

    "Random Forest": RandomForestClassifier(
        n_estimators=300,
        max_depth=5,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    ),

    "Extra Trees": ExtraTreesClassifier(
        n_estimators=300,
        max_depth=5,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1
    ),

    "XGBoost": XGBClassifier(
        n_estimators=150,
        max_depth=3,
        learning_rate=0.1,
        subsample=0.8,
        colsample_bytree=0.8,
        objective="multi:softprob",
        num_class=3,
        eval_metric="mlogloss",
        random_state=42,
        n_jobs=-1
    )
}

# --------------------------------------------------
# 4. 5-FOLD GROUP CROSS VALIDATION
# --------------------------------------------------

cv = StratifiedGroupKFold(
    n_splits=5,
    shuffle=True,
    random_state=42
)

fold_results = []
oof_results = {}

for model_name, model in models.items():

    print("\n" + "=" * 60)
    print("MODEL:", model_name)
    print("=" * 60)

    oof_predictions = np.full(len(df), -1)

    for fold, (train_idx, val_idx) in enumerate(
        cv.split(X, y, groups), start=1
    ):

        X_train = X.iloc[train_idx]
        X_val = X.iloc[val_idx]

        y_train = y.iloc[train_idx]
        y_val = y.iloc[val_idx]

        train_groups = set(groups.iloc[train_idx])
        val_groups = set(groups.iloc[val_idx])

        overlap = train_groups.intersection(val_groups)

        if overlap:
            raise ValueError(
                f"Group leakage detected in fold {fold}"
            )

        current_model = clone(model)

        current_model.fit(X_train, y_train)

        predictions = current_model.predict(X_val)

        oof_predictions[val_idx] = predictions

        accuracy = accuracy_score(
            y_val, predictions
        )

        balanced_acc = balanced_accuracy_score(
            y_val, predictions
        )

        macro_f1 = f1_score(
            y_val,
            predictions,
            average="macro",
            zero_division=0
        )

        fold_results.append({
            "Model": model_name,
            "Fold": fold,
            "Train_Rows": len(train_idx),
            "Validation_Rows": len(val_idx),
            "Group_Overlap": len(overlap),
            "Accuracy": accuracy,
            "Balanced_Accuracy": balanced_acc,
            "Macro_F1": macro_f1
        })

        print(
            f"Fold {fold}: "
            f"Train={len(train_idx)}, "
            f"Validation={len(val_idx)}, "
            f"Overlap={len(overlap)}"
        )

        print(
            f"Accuracy={accuracy:.3f}, "
            f"Balanced Acc={balanced_acc:.3f}, "
            f"Macro F1={macro_f1:.3f}"
        )

    if np.any(oof_predictions == -1):
        raise ValueError(
            f"Some rows were not validated for {model_name}"
        )

    oof_results[model_name] = oof_predictions

# --------------------------------------------------
# 5. SAVE FOLD RESULTS
# --------------------------------------------------

fold_df = pd.DataFrame(fold_results)

fold_df.to_csv(
    OUTPUT / "fold_results.csv",
    index=False
)

summary_df = (
    fold_df.groupby("Model")
    .agg(
        Accuracy_Mean=("Accuracy", "mean"),
        Accuracy_SD=("Accuracy", "std"),
        Balanced_Accuracy_Mean=(
            "Balanced_Accuracy", "mean"
        ),
        Balanced_Accuracy_SD=(
            "Balanced_Accuracy", "std"
        ),
        Macro_F1_Mean=("Macro_F1", "mean"),
        Macro_F1_SD=("Macro_F1", "std")
    )
    .reset_index()
)

summary_df = summary_df.fillna(0)

summary_df.to_csv(
    OUTPUT / "model_comparison_summary.csv",
    index=False
)

print("\n" + "=" * 60)
print("CROSS-VALIDATION SUMMARY")
print("=" * 60)

print(
    summary_df.round(4).to_string(index=False)
)

# --------------------------------------------------
# 6. OUT-OF-FOLD CLASSIFICATION REPORTS
# --------------------------------------------------

for model_name, predictions in oof_results.items():

    print("\n" + "=" * 60)
    print("OUT-OF-FOLD REPORT:", model_name)
    print("=" * 60)

    print(
        classification_report(
            y,
            predictions,
            labels=[0, 1, 2],
            target_names=LABELS,
            zero_division=0
        )
    )

    cm = confusion_matrix(
        y,
        predictions,
        labels=[0, 1, 2]
    )

    cm_df = pd.DataFrame(
        cm,
        index=LABELS,
        columns=LABELS
    )

    safe_name = (
        model_name.lower()
        .replace(" ", "_")
    )

    cm_df.to_csv(
        OUTPUT / f"{safe_name}_confusion_matrix.csv"
    )

    report = classification_report(
        y,
        predictions,
        labels=[0, 1, 2],
        target_names=LABELS,
        output_dict=True,
        zero_division=0
    )

    pd.DataFrame(report).transpose().to_csv(
        OUTPUT / f"{safe_name}_classification_report.csv"
    )

    prediction_df = df[
        ["Student_ID", "School_ID", "Teacher_Label"]
    ].copy()

    prediction_df["Predicted_Label"] = [
        LABELS[p] for p in predictions
    ]

    prediction_df.to_csv(
        OUTPUT / f"{safe_name}_oof_predictions.csv",
        index=False
    )

# --------------------------------------------------
# 7. FINISH
# --------------------------------------------------

print("\n" + "=" * 60)
print("EVALUATION COMPLETED")
print("=" * 60)

print("All results saved in:")
print(OUTPUT)

print("\nGenerated files:")
for file in sorted(OUTPUT.glob("*.csv")):
    print("-", file.name)
