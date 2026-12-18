#!/usr/bin/env python3
"""
ColdWatch cold-start analysis using existing experiment data.

Run from repository root:
    python backend/experiments/cold_start_analysis.py

Separates handler Duration, Init Duration, and workflow-level residual.
No AWS calls are made.
"""
from pathlib import Path
import pandas as pd
import numpy as np

INPUT = Path("backend/experiments/analysis/joined_execution_metrics.csv")
OUTPUT = Path("backend/experiments/analysis/model/cold_start")


def main():
    if not INPUT.exists():
        raise FileNotFoundError(f"Missing {INPUT}; run analyze_experiments.py first.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(INPUT)

    for col in ["duration_ms", "billed_duration_ms", "memory_size_mb",
                "init_duration_ms", "workflow_duration_ms"]:
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df[df.status.eq("SUCCEEDED")].copy()
    df["init_reported"] = df.init_status.eq("init_reported")
    init = df[df.init_reported & df.init_duration_ms.notna()].copy()

    if init.empty:
        raise ValueError("No Init Duration measurements found in the input CSV.")

    # Reported initialization duration by function and memory allocation.
    by_function_memory = init.groupby(
        ["function_name", "memory_size_mb"], as_index=False
    ).agg(
        init_observations=("init_duration_ms", "size"),
        mean_init_ms=("init_duration_ms", "mean"),
        median_init_ms=("init_duration_ms", "median"),
        std_init_ms=("init_duration_ms", "std"),
        min_init_ms=("init_duration_ms", "min"),
        max_init_ms=("init_duration_ms", "max"),
        mean_handler_duration_ms=("duration_ms", "mean"),
        mean_billed_duration_ms=("billed_duration_ms", "mean"),
    )
    by_function_memory.to_csv(OUTPUT / "init_duration_by_function_memory.csv", index=False)

    # One row per workflow; sum Init Duration only where explicitly reported.
    workflow_rows = []
    for (arn, phase, image), g in df.groupby(
        ["execution_arn", "experiment_phase", "image_key"], dropna=False
    ):
        init_sum = float(g.loc[g.init_reported, "init_duration_ms"].fillna(0).sum())
        workflow_rows.append({
            "execution_arn": arn,
            "experiment_phase": phase,
            "image_key": image,
            "workflow_duration_ms": float(g.workflow_duration_ms.iloc[0]),
            "lambda_handler_duration_sum_ms": float(g.duration_ms.sum()),
            "reported_init_count": int(g.init_reported.sum()),
            "reported_init_duration_sum_ms": init_sum,
            "has_reported_init": bool(g.init_reported.any()),
            "workflow_residual_ms": float(
                g.workflow_duration_ms.iloc[0] - g.duration_ms.sum()
            ),
        })
    workflows = pd.DataFrame(workflow_rows)
    workflows.to_csv(OUTPUT / "cold_start_workflow_observations.csv", index=False)

    cold = workflows[workflows.has_reported_init].copy()
    cold_summary = pd.DataFrame([{
        "workflows_with_reported_init": len(cold),
        "all_workflows": len(workflows),
        "reported_init_function_invocations": int(init.shape[0]),
        "mean_reported_init_functions_per_cold_workflow": cold.reported_init_count.mean(),
        "mean_sum_reported_init_ms": cold.reported_init_duration_sum_ms.mean(),
        "median_sum_reported_init_ms": cold.reported_init_duration_sum_ms.median(),
        "mean_workflow_duration_ms": cold.workflow_duration_ms.mean(),
        "median_workflow_duration_ms": cold.workflow_duration_ms.median(),
        "mean_workflow_residual_ms": cold.workflow_residual_ms.mean(),
        "median_workflow_residual_ms": cold.workflow_residual_ms.median(),
    }])
    cold_summary.to_csv(OUTPUT / "cold_start_summary.csv", index=False)

    # A cold-start-aware prediction term for each observed cold workflow:
    # warm handler sum + warm orchestration estimate + observed reported init sum.
    # Warm orchestration estimate is derived from executions with no reported Init.
    warm = workflows[~workflows.has_reported_init]
    warm_overhead = (
        warm.workflow_residual_ms.clip(lower=0).median()
        if not warm.empty else np.nan
    )
    cold["warm_model_component_ms"] = (
        cold.lambda_handler_duration_sum_ms + warm_overhead
    )
    cold["cold_start_aware_predicted_ms"] = (
        cold.warm_model_component_ms + cold.reported_init_duration_sum_ms
    )
    cold["observed_minus_cold_model_ms"] = (
        cold.workflow_duration_ms - cold.cold_start_aware_predicted_ms
    )
    cold.to_csv(OUTPUT / "cold_start_aware_workflow_predictions.csv", index=False)

    report = f"""# ColdWatch Cold-Start Analysis

## Evidence
- Successful workflows analyzed: {len(workflows)}
- Workflows with at least one reported Init Duration: {len(cold)}
- Lambda invocations with reported Init Duration: {len(init)}
- Lambda invocations without reported Init Duration are not assumed to be warm.

## Initialization duration by function and memory
{by_function_memory.to_string(index=False)}

## Workflow-level cold-start summary
{cold_summary.to_string(index=False)}

## Warm orchestration residual
Median non-negative residual from workflows without reported Init Duration: {warm_overhead:.2f} ms.

## Cold-start-aware model
For workflows with reported initialization, the observed initialization component is the sum of Init Duration values explicitly reported by the participating Lambda invocations.

A diagnostic prediction is calculated as:

Predicted workflow duration = sum of Lambda handler Duration + median warm orchestration residual + sum of reported Init Duration.

The difference between this prediction and observed workflow duration is retained in `cold_start_aware_workflow_predictions.csv`.

## Interpretation cautions
- Init Duration is included only when CloudWatch explicitly reported it.
- No-init-reported is not proof of a warm execution environment.
- The sample is small and heterogeneous; initialization estimates are descriptive, not stable population guarantees.
- The workflow residual may include Step Functions orchestration, service latency, scheduling, and measurement effects.
- Verify the Lambda billing semantics and AWS pricing applicable to the deployed runtime before using Init Duration in cost calculations. This script analyzes latency and does not add Init Duration to billed cost.
"""
    (OUTPUT / "cold_start_report.md").write_text(report, encoding="utf-8")

    print("\nCOLDWATCH COLD-START ANALYSIS COMPLETE")
    print(f"Workflows: {len(workflows)}")
    print(f"Workflows with reported initialization: {len(cold)}")
    print(f"Lambda Init Duration observations: {len(init)}")
    print(f"Median warm orchestration residual: {warm_overhead:.2f} ms")
    print("\nINIT DURATION BY FUNCTION AND MEMORY")
    print(by_function_memory.to_string(index=False))
    print("\nCOLD WORKFLOW SUMMARY")
    print(cold_summary.to_string(index=False))
    print(f"\nOutputs saved to: {OUTPUT}")


if __name__ == "__main__":
    main()
