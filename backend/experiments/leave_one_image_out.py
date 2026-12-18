#!/usr/bin/env python3
"""
ColdWatch genuine leave-one-image-out (LOIO) validation.

Run from repository root:
    python backend/experiments/leave_one_image_out.py

Inputs:
  backend/experiments/analysis/joined_execution_metrics.csv
  research/datasets/metadata.csv

Method:
  * use historical_existing executions at the measured baseline configuration
  * exclude executions where ANY Lambda REPORT reported Init Duration
  * aggregate repeated executions into one median workflow observation per image
  * hold out one entire image at a time
  * compare a training-set median baseline against a ridge regression using
    image metadata (file size, dimensions, aspect ratio, pixel count, format)
  * fit preprocessing inside each fold to avoid leakage

This tests generalization across images, unlike holding out repeated runs of
an image that remains in the training set.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import math
import numpy as np
import pandas as pd

FUNCTIONS = [
    "coldwatch-validate-image",
    "coldwatch-resize-image",
    "coldwatch-watermark-image",
    "coldwatch-store-image",
]
BASELINE_MEMORY = {
    "coldwatch-validate-image": 256,
    "coldwatch-resize-image": 512,
    "coldwatch-watermark-image": 512,
    "coldwatch-store-image": 512,
}


def metrics(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    error = predicted - actual
    denom = np.where(actual == 0, np.nan, actual)
    ss_tot = np.sum((actual - np.mean(actual)) ** 2)
    return {
        "n_images": len(actual),
        "MAE_ms": float(np.mean(np.abs(error))),
        "RMSE_ms": float(np.sqrt(np.mean(error ** 2))),
        "MAPE_percent": float(np.nanmean(np.abs(error / denom)) * 100),
        "R2": float(1 - np.sum(error ** 2) / ss_tot) if ss_tot else float("nan"),
        "mean_actual_ms": float(np.mean(actual)),
        "mean_predicted_ms": float(np.mean(predicted)),
    }


def load_manifest(path: Path):
    if not path.exists():
        raise FileNotFoundError(
            f"Image manifest not found: {path}. It must contain filename, folder, "
            "format, width, height, size_bytes (or size_kb)."
        )
    m = pd.read_csv(path)
    required = {"filename", "folder"}
    missing = required - set(m.columns)
    if missing:
        raise ValueError(f"Manifest missing columns: {sorted(missing)}")
    m["image_key"] = (
        "dataset/" + m["folder"].astype(str).str.strip()
        + "/" + m["filename"].astype(str).str.strip()
    )
    if "size_bytes" not in m.columns and "size_kb" in m.columns:
        m["size_bytes"] = pd.to_numeric(m["size_kb"], errors="coerce") * 1024
    for col in ["width", "height", "size_bytes"]:
        if col not in m.columns:
            raise ValueError(f"Manifest requires '{col}' for image-feature validation.")
        m[col] = pd.to_numeric(m[col], errors="coerce")
    if "format" not in m.columns:
        m["format"] = m["filename"].astype(str).str.rsplit(".", n=1).str[-1]
    m["format"] = m["format"].astype(str).str.lower().str.replace(".", "", regex=False)
    m["aspect_ratio"] = m["width"] / m["height"].replace(0, np.nan)
    m["pixel_count"] = m["width"] * m["height"]
    m["log_size_bytes"] = np.log1p(m["size_bytes"].clip(lower=0))
    m["log_pixel_count"] = np.log1p(m["pixel_count"].clip(lower=0))
    return m


def make_features(train, test):
    numeric = ["log_size_bytes", "log_pixel_count", "aspect_ratio"]
    train_num = train[numeric].astype(float)
    test_num = test[numeric].astype(float)
    means = train_num.mean()
    stds = train_num.std(ddof=0).replace(0, 1).fillna(1)
    x_train_num = ((train_num - means) / stds).to_numpy()
    x_test_num = ((test_num - means) / stds).to_numpy()

    # One-hot encoding based only on training categories; unseen test format
    # is represented by all-zero format indicators.
    categories = sorted(train["format"].dropna().unique().tolist())
    train_cat = np.column_stack([
        (train["format"].to_numpy() == cat).astype(float) for cat in categories
    ]) if categories else np.empty((len(train), 0))
    test_cat = np.column_stack([
        (test["format"].to_numpy() == cat).astype(float) for cat in categories
    ]) if categories else np.empty((len(test), 0))

    x_train = np.column_stack([np.ones(len(train)), x_train_num, train_cat])
    x_test = np.column_stack([np.ones(len(test)), x_test_num, test_cat])
    return x_train, x_test


def ridge_predict(x_train, y_train, x_test, alpha=1.0):
    # Do not penalize the intercept.
    penalty = np.eye(x_train.shape[1]) * alpha
    penalty[0, 0] = 0.0
    beta = np.linalg.pinv(x_train.T @ x_train + penalty) @ x_train.T @ y_train
    return x_test @ beta


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="backend/experiments/analysis/joined_execution_metrics.csv")
    parser.add_argument("--manifest", default="research/datasets/metadata.csv")
    parser.add_argument("--output-dir", default="backend/experiments/analysis/model/loio")
    parser.add_argument("--ridge-alpha", type=float, default=1.0)
    args = parser.parse_args()

    input_path = Path(args.input)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if not input_path.exists():
        raise FileNotFoundError(f"Experiment data not found: {input_path}")

    df = pd.read_csv(input_path)
    required = {
        "execution_arn", "image_key", "function_name", "duration_ms",
        "memory_size_mb", "init_status", "workflow_duration_ms",
        "experiment_phase", "status",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Experiment CSV missing columns: {sorted(missing)}")

    df["memory_size_mb"] = pd.to_numeric(df["memory_size_mb"], errors="coerce")
    df["workflow_duration_ms"] = pd.to_numeric(df["workflow_duration_ms"], errors="coerce")
    df = df[
        df["experiment_phase"].eq("historical_existing")
        & df["status"].eq("SUCCEEDED")
        & df["function_name"].isin(FUNCTIONS)
    ].copy()

    for fn, memory in BASELINE_MEMORY.items():
        df = df[(df.function_name != fn) | (df.memory_size_mb == memory)]

    eligible = []
    for (arn, image_key), group in df.groupby(["execution_arn", "image_key"]):
        if set(group.function_name) != set(FUNCTIONS):
            continue
        if group.init_status.fillna("unknown").eq("init_reported").any():
            continue
        eligible.append({
            "execution_arn": arn,
            "image_key": image_key,
            "workflow_duration_ms": float(group.workflow_duration_ms.iloc[0]),
        })
    eligible_df = pd.DataFrame(eligible)
    if eligible_df.empty:
        raise ValueError("No eligible baseline executions after configuration/init filtering.")

    # One independent observation per image, using median across repeats.
    image_targets = eligible_df.groupby("image_key", as_index=False).agg(
        actual_workflow_ms=("workflow_duration_ms", "median"),
        eligible_repetitions=("execution_arn", "nunique"),
    )
    manifest = load_manifest(Path(args.manifest))
    data = image_targets.merge(manifest, on="image_key", how="left", validate="one_to_one")

    missing_meta = data[data[["width", "height", "size_bytes"]].isna().any(axis=1)]
    if not missing_meta.empty:
        raise ValueError(
            "Metadata missing for these image keys: "
            + ", ".join(missing_meta.image_key.astype(str).tolist())
        )
    data.to_csv(out / "loio_image_dataset.csv", index=False)

    feature_cols = [
        "log_size_bytes", "log_pixel_count", "aspect_ratio", "format"
    ]
    predictions = []
    for test_idx in range(len(data)):
        train = data.drop(index=test_idx).reset_index(drop=True)
        test = data.iloc[[test_idx]].reset_index(drop=True)
        x_train, x_test = make_features(train, test)
        y_train = train["actual_workflow_ms"].to_numpy(dtype=float)

        # Simple baselines: training-set mean and median workflow duration.
        baseline_mean_pred = float(np.mean(y_train))
        baseline_median_pred = float(np.median(y_train))
        # Feature model: ridge regression, preprocessing fitted on training fold.
        ridge_pred = float(ridge_predict(
            x_train, y_train, x_test, alpha=args.ridge_alpha
        )[0])

        row = test.iloc[0]
        predictions.append({
            "held_out_image": row.image_key,
            "actual_workflow_ms": float(row.actual_workflow_ms),
            "baseline_mean_prediction_ms": baseline_mean_pred,
            "baseline_median_prediction_ms": baseline_median_pred,
            "ridge_feature_prediction_ms": ridge_pred,
            "baseline_error_ms": baseline_median_pred - float(row.actual_workflow_ms),
            "ridge_error_ms": ridge_pred - float(row.actual_workflow_ms),
            "eligible_repetitions": int(row.eligible_repetitions),
            "file_size_bytes": float(row.size_bytes),
            "width": float(row.width),
            "height": float(row.height),
            "format": row.format,
        })

    pred = pd.DataFrame(predictions)
    pred.to_csv(out / "loio_predictions.csv", index=False)

    summaries = []
    for name, col in [
        ("training_mean_baseline", "baseline_mean_prediction_ms"),
        ("training_median_baseline", "baseline_median_prediction_ms"),
        ("ridge_image_features", "ridge_feature_prediction_ms"),
    ]:
        result = metrics(pred.actual_workflow_ms, pred[col])
        result["model"] = name
        summaries.append(result)
    summary = pd.DataFrame(summaries)[
        ["model", "n_images", "MAE_ms", "RMSE_ms", "MAPE_percent",
         "R2", "mean_actual_ms", "mean_predicted_ms"]
    ]
    summary.to_csv(out / "loio_metrics.csv", index=False)

    report = f"""# ColdWatch Leave-One-Image-Out Validation

## Dataset construction
- Baseline configuration: Validate 256 MB, Resize 512 MB, Watermark 512 MB, Store 512 MB.
- Historical baseline executions with any reported Init Duration were excluded.
- Repeated eligible workflow executions were aggregated to one median target per image.
- Images evaluated: {len(data)}.
- Total eligible executions: {len(eligible_df)}.
- Image features: log file size, log pixel count, aspect ratio, and image format.
- Validation: leave one entire image out; fit preprocessing and regression only on the remaining images.

## Results
{summary.to_string(index=False)}

## Interpretation
The training-mean and training-median baselines predict each held-out image using only aggregate workflow durations from the other training images. The ridge feature model uses image metadata to estimate workflow duration for an image excluded entirely from training.

Compare both models. If the feature model does not improve over the median baseline, the current dataset does not support a reliable image-feature-based predictor. Do not describe the model as generalizing successfully merely because its error is low; consider the number of images and compare it with the baseline.

## Limitations
- Validation is limited to the measured 37-image dataset and baseline memory configuration.
- Images with missing manifest metadata are not silently imputed.
- This is image-level validation, not validation on a separate independently collected dataset.
- Initialization-reported executions are excluded from this ordinary-duration model and will be analyzed separately.
"""
    (out / "loio_report.md").write_text(report, encoding="utf-8")

    print("\nCOLDWATCH LEAVE-ONE-IMAGE-OUT VALIDATION COMPLETE")
    print(f"Eligible baseline executions: {len(eligible_df)}")
    print(f"Images evaluated: {len(data)}")
    print(f"Ridge alpha: {args.ridge_alpha}")
    print("\nMODEL COMPARISON")
    print(summary.to_string(index=False))
    print(f"\nOutputs saved to: {out}")


if __name__ == "__main__":
    main()
