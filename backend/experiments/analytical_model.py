#!/usr/bin/env python3
"""
ColdWatch analytical performance and cost model.

Run from the repository root:
    python backend/experiments/analytical_model.py

Default input:
    backend/experiments/analysis/joined_execution_metrics.csv

Optional image manifest:
    research/datasets/metadata.csv

The model uses measured Lambda records, separates invocations with a reported
Init Duration, estimates orchestration overhead from observed warm-like
workflows, and evaluates all 24 supported memory configurations.
"""
from __future__ import annotations

import argparse
import itertools
import math
from pathlib import Path

import pandas as pd

FUNCTIONS = [
    "coldwatch-validate-image",
    "coldwatch-resize-image",
    "coldwatch-watermark-image",
    "coldwatch-store-image",
]
MEMORY_OPTIONS = {
    "coldwatch-validate-image": [256, 384, 512],
    "coldwatch-resize-image": [384, 512],
    "coldwatch-watermark-image": [384, 512],
    "coldwatch-store-image": [384, 512],
}

# us-east-1, x86 on-demand first-tier list prices.
LAMBDA_GB_SECOND_USD = 0.0000166667
LAMBDA_REQUEST_USD = 0.20 / 1_000_000
STEP_FUNCTION_TRANSITION_USD = 0.000025
# Four Task states in this workflow. Change this if the state machine has
# additional charged states or retries.
STEP_FUNCTION_TRANSITIONS_PER_EXECUTION = 4


def parse_args():
    p = argparse.ArgumentParser(description="Build ColdWatch analytical model and memory optimizer.")
    p.add_argument("--input", default="backend/experiments/analysis/joined_execution_metrics.csv")
    p.add_argument("--manifest", default="research/datasets/metadata.csv")
    p.add_argument("--output-dir", default="backend/experiments/analysis/model")
    p.add_argument("--lambda-rate", type=float, default=LAMBDA_GB_SECOND_USD)
    p.add_argument("--request-rate", type=float, default=LAMBDA_REQUEST_USD)
    p.add_argument("--step-transition-rate", type=float, default=STEP_FUNCTION_TRANSITION_USD)
    p.add_argument("--step-transitions", type=int, default=STEP_FUNCTION_TRANSITIONS_PER_EXECUTION)
    p.add_argument("--monthly-invocations", type=int, default=10000)
    return p.parse_args()


def main():
    args = parse_args()
    input_path = Path(args.input)
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    if not input_path.exists():
        raise FileNotFoundError(
            f"Cannot find {input_path}. Run analyze_experiments.py first, "
            "or pass --input with the joined_execution_metrics.csv path."
        )

    df = pd.read_csv(input_path)
    required = {
        "execution_arn", "image_key", "function_name", "duration_ms",
        "billed_duration_ms", "memory_size_mb", "init_status",
        "workflow_duration_ms", "status",
    }
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Input CSV is missing columns: {sorted(missing)}")

    for c in ["duration_ms", "billed_duration_ms", "memory_size_mb",
              "workflow_duration_ms"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df[df["status"].eq("SUCCEEDED")].copy()
    df = df[df["function_name"].isin(FUNCTIONS)].copy()

    # Keep initialization observations separate. no_init_reported is not
    # treated as proof that an environment was warm; it only means no Init
    # Duration appeared in that REPORT record.
    init_col = df["init_status"].fillna("unknown")
    warm_like = df[~init_col.eq("init_reported")].copy()
    if warm_like.empty:
        raise ValueError("No non-init-reported records are available.")

    # Per-image medians prevent images with more repetitions from dominating
    # the function/memory estimate.
    per_image = (
        warm_like.groupby(["function_name", "memory_size_mb", "image_key"], as_index=False)
        .agg(predicted_duration_ms=("duration_ms", "median"),
             observed_billed_ms=("billed_duration_ms", "median"),
             observations=("duration_ms", "count"))
    )
    per_image.to_csv(out / "per_image_function_model.csv", index=False)

    # Global fallback for a function/memory combination when an image has no
    # direct measurement at that setting.
    function_memory = (
        warm_like.groupby(["function_name", "memory_size_mb"], as_index=False)
        .agg(predicted_duration_ms=("duration_ms", "median"),
             mean_duration_ms=("duration_ms", "mean"),
             std_duration_ms=("duration_ms", "std"),
             median_billed_ms=("billed_duration_ms", "median"),
             invocations=("duration_ms", "count"),
             distinct_images=("image_key", "nunique"))
    )
    function_memory.to_csv(out / "function_memory_model.csv", index=False)

    # Separate cold-start evidence summary; only counts reported Init Duration.
    cold = (
        df.assign(init_reported=init_col.eq("init_reported").values)
        .groupby(["function_name", "memory_size_mb"], as_index=False)
        .agg(total_invocations=("request_id", "count") if "request_id" in df.columns
             else ("duration_ms", "count"),
             init_reports=("init_reported", "sum"))
    )
    cold["init_report_rate"] = cold["init_reports"] / cold["total_invocations"]
    cold.to_csv(out / "initialization_observations.csv", index=False)

    # Estimate orchestration overhead only from executions where no Lambda
    # REPORT record included Init Duration. This is a measured residual:
    # workflow elapsed time minus the sum of handler Duration values.
    exec_rows = (
        warm_like.groupby(["execution_arn", "image_key"], as_index=False)
        .agg(sum_lambda_duration_ms=("duration_ms", "sum"),
             workflow_duration_ms=("workflow_duration_ms", "first"),
             lambda_records=("function_name", "nunique"))
    )
    exec_rows = exec_rows[exec_rows["lambda_records"].eq(4)].copy()
    exec_rows["orchestration_overhead_ms"] = (
        exec_rows["workflow_duration_ms"] - exec_rows["sum_lambda_duration_ms"]
    )
    # Keep non-negative residuals; negative values indicate timing/logging
    # inconsistencies and are excluded from the overhead estimator.
    valid_overhead = exec_rows[exec_rows["orchestration_overhead_ms"] >= 0]
    if valid_overhead.empty:
        raise ValueError("Could not estimate non-negative orchestration overhead.")
    overhead_median = float(valid_overhead["orchestration_overhead_ms"].median())
    overhead_mean = float(valid_overhead["orchestration_overhead_ms"].mean())
    exec_rows.to_csv(out / "observed_workflow_overhead.csv", index=False)

    # Image list from measured dataset, optionally enriched by metadata.
    images = sorted(warm_like["image_key"].dropna().unique().tolist())
    image_meta = pd.DataFrame({"image_key": images})
    manifest_path = Path(args.manifest)
    if manifest_path.exists():
        manifest = pd.read_csv(manifest_path)
        # The manifest filename may be relative to dataset root or just basename.
        if "filename" in manifest.columns:
            def build_image_key(row):
                filename = str(row["filename"])
                if filename.startswith("dataset/"):
                    return filename
                folder = str(row.get("folder", "")).strip("/")
                if folder and folder.lower() != "nan":
                    if folder.startswith("dataset/"):
                        return f"{folder}/{filename}"
                    return f"dataset/{folder}/{filename}"
                return f"dataset/{filename}"
            manifest["image_key"] = manifest.apply(build_image_key, axis=1)
            image_meta = image_meta.merge(manifest, on="image_key", how="left")
        else:
            print(f"WARNING: {manifest_path} has no 'filename' column; metadata not joined.")
    else:
        print(f"NOTE: manifest not found at {manifest_path}; model will use measured image keys only.")

    # Pre-index per-image and global estimates.
    pi = per_image.set_index(["function_name", "memory_size_mb", "image_key"])
    fm = function_memory.set_index(["function_name", "memory_size_mb"])
    images_for_model = image_meta["image_key"].tolist()

    # Model predictions and costs for all 3*2*2*2 = 24 configurations.
    config_rows = []
    prediction_rows = []
    option_lists = [MEMORY_OPTIONS[f] for f in FUNCTIONS]
    for combo in itertools.product(*option_lists):
        config = dict(zip(FUNCTIONS, combo))
        per_image_times = []
        per_image_costs = []
        fallbacks = 0
        for image_key in images_for_model:
            total_duration = 0.0
            total_lambda_cost = 0.0
            for fn in FUNCTIONS:
                mem = config[fn]
                key = (fn, float(mem), image_key)
                if key in pi.index:
                    pred_ms = float(pi.loc[key, "predicted_duration_ms"])
                    billed_ms = float(pi.loc[key, "observed_billed_ms"])
                elif (fn, float(mem)) in fm.index:
                    pred_ms = float(fm.loc[(fn, float(mem)), "predicted_duration_ms"])
                    billed_ms = float(fm.loc[(fn, float(mem)), "median_billed_ms"])
                    fallbacks += 1
                else:
                    raise ValueError(f"No measured estimate for {fn} at {mem} MB.")
                billed_ms = max(0.0, billed_ms)
                total_duration += pred_ms
                total_lambda_cost += (
                    (mem / 1024.0) * (billed_ms / 1000.0) * args.lambda_rate
                    + args.request_rate
                )
                prediction_rows.append({
                    "configuration": " | ".join(f"{f}={config[f]}MB" for f in FUNCTIONS),
                    "image_key": image_key,
                    "function_name": fn,
                    "memory_mb": mem,
                    "predicted_duration_ms": pred_ms,
                    "estimated_billed_duration_ms": billed_ms,
                    "estimated_lambda_cost_usd": (
                        (mem / 1024.0) * (billed_ms / 1000.0) * args.lambda_rate
                        + args.request_rate
                    ),
                })
            workflow_ms = total_duration + overhead_median
            step_cost = args.step_transitions * args.step_transition_rate
            per_image_times.append(workflow_ms)
            per_image_costs.append(total_lambda_cost + step_cost)

        config_rows.append({
            **{f"{fn}_memory_mb": config[fn] for fn in FUNCTIONS},
            "predicted_workflow_ms_mean": sum(per_image_times) / len(per_image_times),
            "predicted_workflow_ms_median": float(pd.Series(per_image_times).median()),
            "estimated_lambda_cost_usd_per_execution_mean": sum(
                c - args.step_transitions * args.step_transition_rate for c in per_image_costs
            ) / len(per_image_costs),
            "estimated_step_functions_cost_usd_per_execution": (
                args.step_transitions * args.step_transition_rate
            ),
            "estimated_total_cost_usd_per_execution_mean": sum(per_image_costs) / len(per_image_costs),
            "estimated_monthly_cost_usd": (
                sum(per_image_costs) / len(per_image_costs) * args.monthly_invocations
            ),
            "fallback_estimates_used": fallbacks,
            "images_evaluated": len(images_for_model),
        })

    configs = pd.DataFrame(config_rows).sort_values(
        ["predicted_workflow_ms_mean", "estimated_total_cost_usd_per_execution_mean"]
    )
    configs.to_csv(out / "memory_configuration_optimizer.csv", index=False)
    pd.DataFrame(prediction_rows).to_csv(out / "per_image_configuration_predictions.csv", index=False)

    # Simple Pareto frontier: no other configuration is both faster and cheaper.
    frontier = []
    for _, row in configs.iterrows():
        dominated = (
            (configs["predicted_workflow_ms_mean"] <= row["predicted_workflow_ms_mean"])
            & (configs["estimated_total_cost_usd_per_execution_mean"]
               <= row["estimated_total_cost_usd_per_execution_mean"])
            & (
                (configs["predicted_workflow_ms_mean"] < row["predicted_workflow_ms_mean"])
                | (configs["estimated_total_cost_usd_per_execution_mean"]
                   < row["estimated_total_cost_usd_per_execution_mean"])
            )
        ).any()
        if not dominated:
            frontier.append(row)
    pd.DataFrame(frontier).to_csv(out / "pareto_frontier.csv", index=False)

    report = [
        "# ColdWatch Analytical Model Results",
        "",
        f"- Successful workflow records used: {df['execution_arn'].nunique()}",
        f"- Lambda records used: {len(df)}",
        f"- Non-init-reported Lambda records used for ordinary-duration model: {len(warm_like)}",
        f"- Distinct images evaluated: {len(images_for_model)}",
        f"- Median measured orchestration residual: {overhead_median:.2f} ms",
        f"- Mean measured orchestration residual: {overhead_mean:.2f} ms",
        f"- Configurations evaluated: {len(configs)}",
        "",
        "## Fastest predicted configuration",
        "",
        configs.iloc[0].to_string(),
        "",
        "## Lowest estimated cost configuration",
        "",
        configs.sort_values("estimated_total_cost_usd_per_execution_mean").iloc[0].to_string(),
        "",
        "## Interpretation and limitations",
        "",
        "- The function model uses median observed handler Duration by function, memory, and image.",
        "- Where an image/memory pair was not directly measured, a function/memory median fallback is used; see fallback_estimates_used.",
        "- Records with a reported Init Duration are excluded from the ordinary-duration model and summarized separately.",
        "- no_init_reported means no Init Duration appeared in the REPORT record; it is not proof of a warm execution environment.",
        "- Workflow duration is modeled as the sum of four predicted handler durations plus the median observed orchestration residual.",
        "- The 24 combinations are analytical predictions, not 24 end-to-end AWS configurations tested experimentally.",
        "- Cost uses the observed median billed duration for each function/memory/image where available, with a function/memory fallback, plus Lambda request charges and configured Step Functions transitions.",
        "- Prices are configurable command-line inputs and represent first-tier us-east-1 x86 on-demand list rates; taxes, data transfer, S3, CloudWatch Logs, free-tier credits, and account-specific discounts are excluded.",
        "- The model is empirical and limited to the measured image dataset and memory settings; it should not be extrapolated beyond them.",
        "",
        "## AWS pricing references",
        "",
        "- Lambda: https://aws.amazon.com/lambda/pricing/",
        "- Step Functions: https://aws.amazon.com/step-functions/pricing/",
    ]
    (out / "model_results.md").write_text("\n".join(report), encoding="utf-8")

    print("\nCOLDWATCH ANALYTICAL MODEL COMPLETE")
    print(f"Outputs: {out}")
    print(f"Images: {len(images_for_model)} | Configurations: {len(configs)}")
    print(f"Median orchestration residual: {overhead_median:.2f} ms")
    print("\nFastest predicted configuration:")
    print(configs.iloc[0].to_string())
    print("\nLowest estimated cost configuration:")
    print(configs.sort_values("estimated_total_cost_usd_per_execution_mean").iloc[0].to_string())
    print("\nRead model_results.md and memory_configuration_optimizer.csv for full results.")


if __name__ == "__main__":
    main()
