#!/usr/bin/env python3
"""
ColdWatch workflow-time model validation (leave-one-execution-out).

Run from repository root:
    python backend/experiments/validate_model.py

Uses historical baseline executions only:
 Validate=256 MB, Resize=512 MB, Watermark=512 MB, Store=512 MB.
 For each held-out workflow, estimates each function's duration from the
 other non-init-reported executions of the SAME image, then estimates
 orchestration overhead from all other eligible workflows.

Images with fewer than two eligible non-init-reported executions are excluded,
because they cannot support an honest within-image holdout prediction.
"""
from pathlib import Path
import math
import numpy as np
import pandas as pd

INPUT = Path("backend/experiments/analysis/joined_execution_metrics.csv")
OUTPUT = Path("backend/experiments/analysis/model/validation")
FUNCTIONS = [
    "coldwatch-validate-image",
    "coldwatch-resize-image",
    "coldwatch-watermark-image",
    "coldwatch-store-image",
]
BASELINE = {
    "coldwatch-validate-image": 256,
    "coldwatch-resize-image": 512,
    "coldwatch-watermark-image": 512,
    "coldwatch-store-image": 512,
}


def metrics(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    errors = predicted - actual
    mae = np.mean(np.abs(errors))
    rmse = np.sqrt(np.mean(errors ** 2))
    nonzero = actual != 0
    mape = np.mean(np.abs(errors[nonzero] / actual[nonzero])) * 100
    ss_res = np.sum(errors ** 2)
    ss_tot = np.sum((actual - np.mean(actual)) ** 2)
    r2 = 1 - ss_res / ss_tot if ss_tot else float("nan")
    return {
        "n": len(actual),
        "MAE_ms": mae,
        "RMSE_ms": rmse,
        "MAPE_percent": mape,
        "R2": r2,
        "mean_actual_ms": np.mean(actual),
        "mean_predicted_ms": np.mean(predicted),
    }


def main():
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing {INPUT}. Run analyze_experiments.py first.")
    out = OUTPUT
    out.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(INPUT)

    required = {
        "execution_arn", "image_key", "function_name", "duration_ms",
        "memory_size_mb", "init_status", "workflow_duration_ms",
        "experiment_phase", "status",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    df["memory_size_mb"] = pd.to_numeric(df["memory_size_mb"], errors="coerce")
    df["duration_ms"] = pd.to_numeric(df["duration_ms"], errors="coerce")
    df["workflow_duration_ms"] = pd.to_numeric(df["workflow_duration_ms"], errors="coerce")

    # Use only historical baseline executions at the exact measured baseline.
    df = df[df.experiment_phase.eq("historical_existing")]
    df = df[df.status.eq("SUCCEEDED") & df.function_name.isin(FUNCTIONS)].copy()
    for fn, mem in BASELINE.items():
        df = df[(df.function_name != fn) | (df.memory_size_mb == mem)]

    # Require four distinct Lambda functions and no reported Init Duration.
    execution_rows = []
    for (arn, image_key), group in df.groupby(["execution_arn", "image_key"]):
        if set(group.function_name) != set(FUNCTIONS):
            continue
        if group.init_status.fillna("unknown").eq("init_reported").any():
            continue
        record = {
            "execution_arn": arn,
            "image_key": image_key,
            "actual_workflow_ms": float(group.workflow_duration_ms.iloc[0]),
        }
        for fn in FUNCTIONS:
            row = group[group.function_name.eq(fn)].iloc[0]
            record[f"{fn}_actual_ms"] = float(row.duration_ms)
        record["sum_actual_lambda_ms"] = sum(record[f"{fn}_actual_ms"] for fn in FUNCTIONS)
        record["observed_overhead_ms"] = (
            record["actual_workflow_ms"] - record["sum_actual_lambda_ms"]
        )
        execution_rows.append(record)

    executions = pd.DataFrame(execution_rows)
    if executions.empty:
        raise ValueError("No eligible baseline executions after filtering.")

    # Require at least two non-init observations per image to perform a
    # within-image holdout; otherwise a same-image training observation
    # would not exist for that held-out execution.
    image_counts = executions.groupby("image_key").size()
    eligible_images = set(image_counts[image_counts >= 2].index)
    excluded_images = sorted(set(image_counts.index) - eligible_images)
    executions = executions[executions.image_key.isin(eligible_images)].copy()

    predictions = []
    for _, test in executions.iterrows():
        train = executions[executions.execution_arn.ne(test.execution_arn)]
        same_image_train = train[train.image_key.eq(test.image_key)]
        if same_image_train.empty or train.empty:
            continue

        predicted_lambda_sum = 0.0
        predicted_function_values = {}
        for fn in FUNCTIONS:
            value = float(same_image_train[f"{fn}_actual_ms"].median())
            predicted_function_values[f"{fn}_predicted_ms"] = value
            predicted_lambda_sum += value

        # The test execution is excluded from overhead estimation.
        overhead = float(train.observed_overhead_ms.clip(lower=0).median())
        predicted_workflow = predicted_lambda_sum + overhead
        predictions.append({
            "execution_arn": test.execution_arn,
            "image_key": test.image_key,
            "actual_workflow_ms": test.actual_workflow_ms,
            "predicted_workflow_ms": predicted_workflow,
            "prediction_error_ms": predicted_workflow - test.actual_workflow_ms,
            "absolute_error_ms": abs(predicted_workflow - test.actual_workflow_ms),
            "training_repeats_same_image": len(same_image_train),
            "training_workflows_for_overhead": len(train),
            "predicted_orchestration_overhead_ms": overhead,
            "actual_orchestration_residual_ms": test.observed_overhead_ms,
            **predicted_function_values,
        })

    result = pd.DataFrame(predictions)
    if result.empty:
        raise ValueError("No holdout predictions could be generated.")

    result.to_csv(out / "holdout_predictions.csv", index=False)
    summary = pd.DataFrame([metrics(result.actual_workflow_ms, result.predicted_workflow_ms)])
    summary.to_csv(out / "validation_metrics.csv", index=False)

    # Function-level diagnostic metrics, using same-image held-out predictions.
    function_metrics = []
    for fn in FUNCTIONS:
        actual = []
        predicted = []
        # Each holdout function prediction is compared with its corresponding
        # actual Lambda Duration.
        for _, pred in result.iterrows():
            original = executions[executions.execution_arn.eq(pred.execution_arn)].iloc[0]
            actual.append(float(original[f"{fn}_actual_ms"]))
            predicted.append(float(pred[f"{fn}_predicted_ms"]))
        function_metrics.append({"function_name": fn, **metrics(actual, predicted)})
    pd.DataFrame(function_metrics).to_csv(out / "function_validation_metrics.csv", index=False)

    report = f"""# ColdWatch Workflow-Time Model Validation

## Validation design
- Method: leave-one-execution-out holdout.
- Dataset: historical baseline configuration only.
- Baseline: Validate 256 MB, Resize 512 MB, Watermark 512 MB, Store 512 MB.
- Cold-start evidence: executions with any Lambda REPORT containing Init Duration were excluded.
- Per-function predictions: median duration from other non-init-reported executions of the same image.
- Orchestration prediction: median non-negative orchestration residual from all other eligible workflows.
- Images with fewer than two eligible executions were excluded: {', '.join(excluded_images) if excluded_images else 'None'}.
- Eligible held-out workflows: {len(result)}.
- Eligible images: {result.image_key.nunique()}.

## Workflow-time validation metrics
{summary.to_string(index=False)}

## Per-function duration diagnostics
{pd.DataFrame(function_metrics).to_string(index=False)}

## Interpretation
MAE is the average absolute prediction error in milliseconds. RMSE penalizes larger errors more heavily. MAPE expresses average absolute error as a percentage of actual workflow duration. R-squared describes explained variance and can be negative when predictions perform worse than the mean baseline.

This is a small repeated-measurement dataset. Results describe predictive performance for the measured baseline images and configuration, not unseen image distributions or untested memory configurations. Since only repeated executions of the same image are used for per-image predictions, this validation assesses repeatability more directly than generalization to new images.
"""
    (out / "validation_report.md").write_text(report, encoding="utf-8")

    print("\nCOLDWATCH MODEL VALIDATION COMPLETE")
    print(f"Eligible images: {result.image_key.nunique()}")
    print(f"Held-out workflow predictions: {len(result)}")
    print(f"Excluded images with insufficient repeats: {excluded_images or 'None'}")
    print("\nWORKFLOW VALIDATION METRICS")
    print(summary.to_string(index=False))
    print("\nFUNCTION-LEVEL DIAGNOSTICS")
    print(pd.DataFrame(function_metrics).to_string(index=False))
    print(f"\nOutputs saved to: {out}")


if __name__ == "__main__":
    main()
