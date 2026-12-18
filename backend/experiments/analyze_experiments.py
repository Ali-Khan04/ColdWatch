"""
ColdWatch experiment analysis
-----------------------------
Reads:
  backend/experiments/results/lambda_metrics.csv
  backend/experiments/results/workflow_results.csv

Writes:
  backend/experiments/analysis/
    lambda_summary.csv
    workflow_summary.csv
    execution_configuration_audit.csv
    joined_execution_metrics.csv

Run from repository root:
  python backend/experiments/analyze_experiments.py
"""

from pathlib import Path
import sys
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent.parent
RESULTS_DIR = BASE_DIR / "results"
OUTPUT_DIR = BASE_DIR / "analysis"

LAMBDA_FILE = RESULTS_DIR / "lambda_metrics.csv"
WORKFLOW_FILE = RESULTS_DIR / "workflow_results.csv"

FUNCTIONS = [
    "coldwatch-validate-image",
    "coldwatch-resize-image",
    "coldwatch-watermark-image",
    "coldwatch-store-image",
]

REQUIRED_LAMBDA = {
    "experiment_phase", "execution_name", "execution_arn", "image_key",
    "function_name", "request_id", "duration_ms", "billed_duration_ms",
    "memory_size_mb", "max_memory_used_mb", "init_duration_ms", "init_status",
}
REQUIRED_WORKFLOW = {
    "experiment_phase", "execution_name", "execution_arn", "image_key",
    "status", "start_time_utc", "stop_time_utc",
    "workflow_duration_ms", "lambda_count",
}


def require_columns(df, required, filename):
    missing = required - set(df.columns)
    if missing:
        raise ValueError(
            f"{filename} is missing required columns: {sorted(missing)}"
        )


def main():
    if not LAMBDA_FILE.exists() or not WORKFLOW_FILE.exists():
        raise FileNotFoundError(
            "Could not find both result CSVs. Expected:\n"
            f"  {LAMBDA_FILE}\n  {WORKFLOW_FILE}"
        )

    lambdas = pd.read_csv(LAMBDA_FILE)
    workflows = pd.read_csv(WORKFLOW_FILE)

    require_columns(lambdas, REQUIRED_LAMBDA, LAMBDA_FILE.name)
    require_columns(workflows, REQUIRED_WORKFLOW, WORKFLOW_FILE.name)

    # Normalize numeric fields.
    numeric_lambda = [
        "duration_ms", "billed_duration_ms", "memory_size_mb",
        "max_memory_used_mb", "init_duration_ms",
    ]
    for col in numeric_lambda:
        lambdas[col] = pd.to_numeric(lambdas[col], errors="coerce")

    workflows["workflow_duration_ms"] = pd.to_numeric(
        workflows["workflow_duration_ms"], errors="coerce"
    )
    workflows["lambda_count"] = pd.to_numeric(
        workflows["lambda_count"], errors="coerce"
    )

    # Basic integrity checks.
    duplicate_request_ids = int(lambdas["request_id"].duplicated().sum())
    duplicate_execution_arns = int(workflows["execution_arn"].duplicated().sum())
    failed_workflows = int((workflows["status"] != "SUCCEEDED").sum())
    wrong_lambda_counts = int((workflows["lambda_count"] != 4).sum())

    # Check that each successful workflow has four Lambda rows.
    lambda_per_execution = (
        lambdas.groupby("execution_arn")["request_id"].nunique()
    )
    workflow_arns = set(workflows["execution_arn"])
    lambda_arns = set(lambda_per_execution.index)
    missing_lambda_execution = workflow_arns - lambda_arns
    extra_lambda_execution = lambda_arns - workflow_arns

    # Check each execution's actual memory settings. This is important:
    # phase labels describe the intended target function, but configurations
    # may differ across executions within the same phase.
    config = (
        lambdas.pivot_table(
            index=["experiment_phase", "execution_arn", "execution_name", "image_key"],
            columns="function_name",
            values="memory_size_mb",
            aggfunc="first",
        )
        .reset_index()
    )
    for fn in FUNCTIONS:
        if fn not in config.columns:
            config[fn] = pd.NA

    config["configuration_signature"] = config[FUNCTIONS].apply(
        lambda row: " | ".join(
            f"{fn.replace('coldwatch-', '')}={row[fn]}MB"
            for fn in FUNCTIONS
        ),
        axis=1,
    )

    phase_config_counts = (
        config.groupby(["experiment_phase", "configuration_signature"])
        .size()
        .reset_index(name="workflow_executions")
    )

    # Attach workflow-level elapsed time to each Lambda invocation.
    joined = lambdas.merge(
        workflows[
            ["execution_arn", "status", "workflow_duration_ms", "start_time_utc"]
        ],
        on="execution_arn",
        how="left",
        validate="many_to_one",
    )

    # Summary by function, observed memory, input image, and init reporting.
    lambda_summary = (
        lambdas.groupby(
            ["experiment_phase", "function_name", "memory_size_mb", "image_key",
             "init_status"],
            dropna=False,
        )
        .agg(
            invocations=("request_id", "count"),
            mean_duration_ms=("duration_ms", "mean"),
            median_duration_ms=("duration_ms", "median"),
            std_duration_ms=("duration_ms", "std"),
            mean_billed_duration_ms=("billed_duration_ms", "mean"),
            mean_max_memory_used_mb=("max_memory_used_mb", "mean"),
            init_duration_reports=("init_duration_ms", "count"),
        )
        .reset_index()
    )

    # Broader summary without image/init split, for compact comparison tables.
    compact_summary = (
        lambdas.groupby(
            ["experiment_phase", "function_name", "memory_size_mb"],
            dropna=False,
        )
        .agg(
            invocations=("request_id", "count"),
            mean_duration_ms=("duration_ms", "mean"),
            median_duration_ms=("duration_ms", "median"),
            std_duration_ms=("duration_ms", "std"),
            mean_billed_duration_ms=("billed_duration_ms", "mean"),
            mean_max_memory_used_mb=("max_memory_used_mb", "mean"),
            init_reported_count=("init_duration_ms", "count"),
        )
        .reset_index()
    )

    workflow_summary = (
        workflows.groupby(["experiment_phase", "status"])
        .agg(
            workflow_executions=("execution_arn", "count"),
            mean_workflow_ms=("workflow_duration_ms", "mean"),
            median_workflow_ms=("workflow_duration_ms", "median"),
            std_workflow_ms=("workflow_duration_ms", "std"),
            min_workflow_ms=("workflow_duration_ms", "min"),
            max_workflow_ms=("workflow_duration_ms", "max"),
        )
        .reset_index()
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    compact_summary.to_csv(OUTPUT_DIR / "lambda_summary.csv", index=False)
    lambda_summary.to_csv(OUTPUT_DIR / "lambda_summary_by_image_init.csv", index=False)
    workflow_summary.to_csv(OUTPUT_DIR / "workflow_summary.csv", index=False)
    config.to_csv(OUTPUT_DIR / "execution_configuration_audit.csv", index=False)
    phase_config_counts.to_csv(
        OUTPUT_DIR / "phase_configuration_counts.csv", index=False
    )
    joined.to_csv(OUTPUT_DIR / "joined_execution_metrics.csv", index=False)

    print("\n========== COLDWATCH DATA AUDIT ==========")
    print(f"Lambda records:                 {len(lambdas)}")
    print(f"Workflow records:               {len(workflows)}")
    print(f"Successful workflows:           {(workflows['status'] == 'SUCCEEDED').sum()}")
    print(f"Failed/non-success workflows:   {failed_workflows}")
    print(f"Lambda rows with non-4 count:    {wrong_lambda_counts}")
    print(f"Duplicate Lambda request IDs:    {duplicate_request_ids}")
    print(f"Duplicate workflow ARNs:         {duplicate_execution_arns}")
    print(f"Workflow ARNs missing Lambda:    {len(missing_lambda_execution)}")
    print(f"Lambda ARNs absent workflow CSV: {len(extra_lambda_execution)}")

    print("\n========== RECORDS BY PHASE ==========")
    print(
        workflows.groupby("experiment_phase")
        .size()
        .rename("workflow_runs")
        .to_string()
    )

    print("\n========== ACTUAL CONFIGURATIONS BY PHASE ==========")
    print(phase_config_counts.to_string(index=False))

    print("\n========== LAMBDA SUMMARY ==========")
    print(
        compact_summary.round(2).to_string(index=False)
    )

    print("\n========== OUTPUT FILES ==========")
    for path in sorted(OUTPUT_DIR.glob("*.csv")):
        print(path)

    print(
        "\nNOTE: Use execution_configuration_audit.csv before comparing "
        "workflow durations across phases. A phase may contain more than "
        "one four-function memory configuration."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        raise
