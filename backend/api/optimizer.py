"""Multi-objective budget and performance optimization for ColdWatch."""

import itertools
import math

try:
    from estimator import FUNCTIONS, estimate_workload
except ImportError:
    from .estimator import FUNCTIONS, estimate_workload


OBJECTIVES = {
    "fastest_within_budget": "Fastest within budget",
    "cheapest_under_latency": "Cheapest under latency target",
    "balanced": "Balanced performance and cost",
}


def _positive_number(value, label, *, allow_zero=False):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{label} must be a valid number.")

    minimum_ok = result >= 0 if allow_zero else result > 0
    if not math.isfinite(result) or not minimum_ok:
        qualifier = "zero or greater" if allow_zero else "greater than zero"
        raise ValueError(f"{label} must be {qualifier}.")
    return result


def _pareto_frontier(candidates):
    """Return options not dominated on both latency and monthly cost."""
    frontier = []
    for candidate in candidates:
        dominated = any(
            other is not candidate
            and other["predicted_workflow_ms"]
            <= candidate["predicted_workflow_ms"]
            and other["estimated_monthly_cost_usd"]
            <= candidate["estimated_monthly_cost_usd"]
            and (
                other["predicted_workflow_ms"]
                < candidate["predicted_workflow_ms"]
                or other["estimated_monthly_cost_usd"]
                < candidate["estimated_monthly_cost_usd"]
            )
            for other in candidates
        )
        if not dominated:
            frontier.append(candidate)

    return sorted(
        frontier,
        key=lambda item: (
            item["predicted_workflow_ms"],
            item["estimated_monthly_cost_usd"],
        ),
    )


def optimize_under_budget(payload):
    """
    Evaluate all 24 experimentally supported Lambda memory configurations.

    Every image is treated as one workflow execution. The monthly image
    count therefore drives the projected monthly cost directly.

    Objectives:
      - fastest_within_budget: minimum latency under the monthly budget;
      - cheapest_under_latency: minimum cost under both the budget and
        user-defined workflow latency target;
      - balanced: minimum 50/50 normalized latency-cost score under budget.
    """
    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    monthly_budget = _positive_number(
        payload.get("monthly_budget_usd"),
        "Monthly budget",
    )

    objective_key = str(
        payload.get("objective", "fastest_within_budget")
    ).strip().lower()
    if objective_key not in OBJECTIVES:
        choices = ", ".join(OBJECTIVES)
        raise ValueError(f"Objective must be one of: {choices}.")

    # New contract accepts a direct monthly image count. The legacy fields
    # remain supported during rollout so older clients do not break.
    if payload.get("monthly_images") is not None:
        monthly_images_value = payload["monthly_images"]
    else:
        try:
            legacy_images_per_workload = float(
                payload.get("images_per_workload", 1)
            )
            legacy_monthly_workloads = float(
                payload.get("monthly_workloads", 10000)
            )
        except (TypeError, ValueError):
            raise ValueError("Monthly image count must be a whole number.")
        monthly_images_value = (
            legacy_images_per_workload * legacy_monthly_workloads
        )

    try:
        monthly_images_float = float(monthly_images_value)
    except (TypeError, ValueError):
        raise ValueError("Monthly image count must be a whole number.")

    if (
        not math.isfinite(monthly_images_float)
        or not monthly_images_float.is_integer()
        or not 1 <= monthly_images_float <= 1_000_000
    ):
        raise ValueError(
            "Monthly image count must be a whole number from 1 to 1,000,000."
        )
    monthly_images = int(monthly_images_float)

    max_latency_ms = None
    if objective_key == "cheapest_under_latency":
        max_latency_ms = _positive_number(
            payload.get("max_workflow_latency_ms"),
            "Maximum workflow latency",
        )

    image_size = str(payload.get("image_size", "medium")).lower()
    cold_start_mode = str(
        payload.get("cold_start_mode", "observed_mix")
    ).lower()

    # Each image is an independent Step Functions workflow execution.
    base_input = {
        "image_size": image_size,
        "images_per_workload": 1,
        "monthly_workloads": monthly_images,
        "cold_start_mode": cold_start_mode,
    }

    function_keys = list(FUNCTIONS)
    memory_options = [FUNCTIONS[key][2] for key in function_keys]
    candidates = []

    for combination in itertools.product(*memory_options):
        memory_configuration = dict(zip(function_keys, combination))
        prediction = estimate_workload({
            **base_input,
            "memory_configuration": memory_configuration,
        })

        predictions = prediction["predictions"]
        costs = prediction["costs"]

        candidates.append({
            "memory_configuration": memory_configuration,
            "predicted_workflow_ms": predictions["selected_workflow_ms"],
            "predicted_workload_ms": predictions["selected_workload_ms"],
            "estimated_per_image_cost_usd": costs["total_per_image_usd"],
            "estimated_monthly_cost_usd": costs[
                "estimated_monthly_cost_usd"
            ],
            "monthly_lambda_cost_usd": costs["monthly_lambda_cost_usd"],
            "monthly_step_functions_cost_usd": costs[
                "monthly_step_functions_cost_usd"
            ],
        })

    fastest_overall = min(
        candidates,
        key=lambda item: (
            item["predicted_workflow_ms"],
            item["estimated_monthly_cost_usd"],
        ),
    )
    cheapest_overall = min(
        candidates,
        key=lambda item: (
            item["estimated_monthly_cost_usd"],
            item["predicted_workflow_ms"],
        ),
    )

    within_budget = [
        item for item in candidates
        if item["estimated_monthly_cost_usd"] <= monthly_budget + 1e-12
    ]

    if objective_key == "cheapest_under_latency":
        feasible = [
            item for item in within_budget
            if item["predicted_workflow_ms"] <= max_latency_ms
        ]
        feasible.sort(
            key=lambda item: (
                item["estimated_monthly_cost_usd"],
                item["predicted_workflow_ms"],
            )
        )
        recommendation = feasible[0] if feasible else None
        explanation = (
            "Selected the lowest-cost configuration that meets both your "
            "workflow latency target and monthly budget."
            if recommendation else
            "No measured configuration meets both your workflow latency "
            "target and monthly budget. Adjust one or both constraints."
        )
    elif objective_key == "balanced":
        feasible = within_budget
        latency_values = [item["predicted_workflow_ms"] for item in candidates]
        cost_values = [
            item["estimated_monthly_cost_usd"] for item in candidates
        ]
        latency_min, latency_max = min(latency_values), max(latency_values)
        cost_min, cost_max = min(cost_values), max(cost_values)

        for item in candidates:
            latency_score = (
                (item["predicted_workflow_ms"] - latency_min)
                / (latency_max - latency_min)
                if latency_max > latency_min else 0.0
            )
            cost_score = (
                (item["estimated_monthly_cost_usd"] - cost_min)
                / (cost_max - cost_min)
                if cost_max > cost_min else 0.0
            )
            item["normalized_latency_score"] = round(latency_score, 6)
            item["normalized_cost_score"] = round(cost_score, 6)
            item["balanced_score"] = round(
                0.5 * latency_score + 0.5 * cost_score, 6
            )

        recommendation = (
            min(feasible, key=lambda item: (
                item["balanced_score"],
                item["predicted_workflow_ms"],
                item["estimated_monthly_cost_usd"],
            ))
            if feasible else None
        )
        explanation = (
            "Selected the lowest combined score, giving equal 50% weight "
            "to normalized workflow latency and monthly cost, among "
            "configurations within your budget."
            if recommendation else
            "No measured configuration fits within your monthly budget. "
            "Increase the budget to see feasible options."
        )
    else:
        feasible = within_budget
        feasible.sort(
            key=lambda item: (
                item["predicted_workflow_ms"],
                item["estimated_monthly_cost_usd"],
            )
        )
        recommendation = feasible[0] if feasible else None
        explanation = (
            "Selected the fastest measured configuration that stays "
            "within your monthly budget."
            if recommendation else
            "No measured configuration fits within your monthly budget. "
            "Increase the budget to see feasible options."
        )

    cheapest_feasible = (
        min(
            feasible,
            key=lambda item: (
                item["estimated_monthly_cost_usd"],
                item["predicted_workflow_ms"],
            ),
        )
        if feasible else None
    )
    fastest_feasible = (
        min(
            feasible,
            key=lambda item: (
                item["predicted_workflow_ms"],
                item["estimated_monthly_cost_usd"],
            ),
        )
        if feasible else None
    )

    normalized_input = {
        "image_size": image_size,
        "monthly_images": monthly_images,
        "cold_start_mode": cold_start_mode,
        "monthly_budget_usd": monthly_budget,
        "objective": objective_key,
        "max_workflow_latency_ms": max_latency_ms,
    }

    assumptions = [
        "All 24 configurations are evaluated using the existing matched-image experimental predictions.",
        "Only directly measured function-memory configurations are considered.",
        "Each image is modelled as one independent Step Functions workflow execution.",
        "Monthly image count scales the projected Lambda and Step Functions cost linearly.",
        "Workflow latency is a per-image execution estimate; monthly image volume does not multiply per-image latency.",
        "The balanced objective uses equal 50% weights on normalized latency and monthly cost across the 24 evaluated configurations.",
        "Concurrency, retries, throughput effects, and workload interference are not modelled.",
        "The cost estimate includes Lambda and Step Functions only; S3, CloudWatch Logs, data transfer, taxes, and account-specific discounts are excluded.",
        "The observed-mix cold-start assumption uses the historical initialization-reporting proxy from the existing estimator.",
    ]

    return {
        "input": normalized_input,
        "objective_key": objective_key,
        "objective": OBJECTIVES[objective_key],
        "selection_explanation": explanation,
        "feasible": recommendation is not None,
        "evaluated_configurations": len(candidates),
        "feasible_configuration_count": len(feasible),
        "constraints": {
            "monthly_budget_usd": monthly_budget,
            "max_workflow_latency_ms": max_latency_ms,
        },
        "recommended_configuration": recommendation,
        "cheapest_feasible_configuration": cheapest_feasible,
        "fastest_feasible_configuration": fastest_feasible,
        "fastest_overall_configuration": fastest_overall,
        "cheapest_overall_configuration": cheapest_overall,
        "feasible_configurations": feasible,
        "pareto_frontier": _pareto_frontier(feasible),
        "assumptions": assumptions,
    }
