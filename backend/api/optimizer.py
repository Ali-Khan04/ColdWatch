"""Budget-constrained optimization for ColdWatch."""

import itertools
import math

try:
    from estimator import FUNCTIONS, estimate_workload
except ImportError:
    from .estimator import FUNCTIONS, estimate_workload


def optimize_under_budget(payload):
    """
    Evaluate every directly supported memory configuration.

    Objective:
        Minimize predicted workflow latency.

    Constraint:
        Estimated monthly cost <= user-defined monthly budget.

    All candidate predictions use the existing empirical model.
    No unmeasured memory settings or synthetic performance values
    are introduced.
    """

    if not isinstance(payload, dict):
        raise ValueError("Request body must be a JSON object.")

    try:
        monthly_budget = float(
            payload.get("monthly_budget_usd")
        )
    except (TypeError, ValueError):
        raise ValueError(
            "A valid monthly budget in USD is required."
        )

    if (
        not math.isfinite(monthly_budget)
        or monthly_budget <= 0
    ):
        raise ValueError(
            "Monthly budget must be greater than zero."
        )

    # Preserve the user's workload assumptions.
    base_input = {
        "image_size": payload.get("image_size", "medium"),
        "images_per_workload": payload.get(
            "images_per_workload", 1
        ),
        "monthly_workloads": payload.get(
            "monthly_workloads", 10000
        ),
        "cold_start_mode": payload.get(
            "cold_start_mode", "observed_mix"
        ),
    }

    function_keys = list(FUNCTIONS.keys())

    # Generate every supported combination:
    # Validate:   256, 384, 512 MB
    # Resize:     384, 512 MB
    # Watermark:  384, 512 MB
    # Store:      384, 512 MB
    memory_options = [
        FUNCTIONS[key][2]
        for key in function_keys
    ]

    candidates = []

    for combination in itertools.product(*memory_options):
        memory_configuration = dict(
            zip(function_keys, combination)
        )

        request = {
            **base_input,
            "memory_configuration": memory_configuration,
        }

        prediction = estimate_workload(request)

        latency_ms = prediction["predictions"][
            "selected_workflow_ms"
        ]

        workload_latency_ms = prediction["predictions"][
            "selected_workload_ms"
        ]

        costs = prediction["costs"]

        candidate = {
            "memory_configuration": memory_configuration,
            "predicted_workflow_ms": latency_ms,
            "predicted_workload_ms": workload_latency_ms,
            "estimated_per_image_cost_usd": (
                costs["total_per_image_usd"]
            ),
            "estimated_monthly_cost_usd": (
                costs["estimated_monthly_cost_usd"]
            ),
            "monthly_lambda_cost_usd": (
                costs["monthly_lambda_cost_usd"]
            ),
            "monthly_step_functions_cost_usd": (
                costs["monthly_step_functions_cost_usd"]
            ),
        }

        candidates.append(candidate)

    # Fastest configuration overall.
    fastest_overall = min(
        candidates,
        key=lambda item: (
            item["predicted_workflow_ms"],
            item["estimated_monthly_cost_usd"],
        ),
    )

    # Configurations satisfying the monthly budget.
    feasible = [
        candidate
        for candidate in candidates
        if candidate["estimated_monthly_cost_usd"]
        <= monthly_budget + 1e-12
    ]

    feasible.sort(
        key=lambda item: (
            item["predicted_workflow_ms"],
            item["estimated_monthly_cost_usd"],
        )
    )

    recommendation = feasible[0] if feasible else None

    cheapest_feasible = (
        min(
            feasible,
            key=lambda item: item["estimated_monthly_cost_usd"],
        )
        if feasible
        else None
    )

    cheapest_overall = min(
        candidates,
        key=lambda item: item["estimated_monthly_cost_usd"],
    )

    # Pareto frontier among feasible configurations.
    # A candidate is dominated if another is both faster
    # or equal in latency and cheaper or equal in cost,
    # with at least one strict improvement.
    pareto_frontier = []

    for candidate in feasible:
        dominated = any(
            (
                other["predicted_workflow_ms"]
                <= candidate["predicted_workflow_ms"]
                and
                other["estimated_monthly_cost_usd"]
                <= candidate["estimated_monthly_cost_usd"]
                and
                (
                    other["predicted_workflow_ms"]
                    < candidate["predicted_workflow_ms"]
                    or
                    other["estimated_monthly_cost_usd"]
                    < candidate["estimated_monthly_cost_usd"]
                )
            )
            for other in feasible
            if other is not candidate
        )

        if not dominated:
            pareto_frontier.append(candidate)

    pareto_frontier.sort(
        key=lambda item: (
            item["predicted_workflow_ms"],
            item["estimated_monthly_cost_usd"],
        )
    )

    normalized_input = {
        **base_input,
        "monthly_budget_usd": monthly_budget,
    }

    return {
        "input": normalized_input,
        "objective": (
            "Minimize predicted workflow latency "
            "subject to the monthly cost budget."
        ),
        "feasible": recommendation is not None,
        "evaluated_configurations": len(candidates),
        "feasible_configuration_count": len(feasible),
        "recommended_configuration": recommendation,
        "cheapest_feasible_configuration": cheapest_feasible,
        "fastest_overall_configuration": fastest_overall,
        "cheapest_overall_configuration": cheapest_overall,
        "feasible_configurations": feasible,
        "pareto_frontier": pareto_frontier,
        "assumptions": [
            "All 24 configurations are evaluated using the existing matched-image experimental predictions.",
            "Only directly measured function, memory, and image combinations are considered.",
            "The optimization objective is minimum predicted workflow latency under the monthly budget.",
            "Monthly cost scales linearly with the number of image executions.",
            "For multiple images per workload, latency is estimated using the existing sequential linear-scaling assumption.",
            "Concurrency, retries, throughput effects, and workload interference are not modeled.",
            "The cost estimate includes Lambda and Step Functions only; S3, CloudWatch Logs, data transfer, taxes, and account-specific discounts are excluded.",
            "The observed-mix cold-start assumption remains the historical initialization-reporting proxy used by the existing estimator.",
        ],
    }
