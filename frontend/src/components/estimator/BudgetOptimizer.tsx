"use client";

import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowDownUp,
  BadgeCheck,
  CircleAlert,
  LoaderCircle,
  Wallet,
} from "lucide-react";

import {
  optimizeUnderBudget,
  type OptimizationRequest,
  type OptimizationResponse,
  type OptimizationCandidate,
} from "@/lib/api";

type Props = {
  imageSize: OptimizationRequest["image_size"];
  monthlyImages: number;
  onMonthlyImagesChange: (value: number) => void;
  coldStartMode: OptimizationRequest["cold_start_mode"];
  autoRunKey?: string;
};

const OBJECTIVE_OPTIONS = [
  {
    value: "fastest_within_budget",
    label: "Fastest within budget",
    description:
      "Choose the lowest-latency configuration that stays within your monthly spending limit.",
  },
  {
    value: "cheapest_under_latency",
    label: "Cheapest under latency target",
    description:
      "Choose the lowest-cost configuration that meets your latency target and monthly budget.",
  },
  {
    value: "balanced",
    label: "Balanced performance and cost",
    description:
      "Balance normalized latency and monthly cost equally, among configurations within your budget.",
  },
] as const;

function money(value: number): string {
  return `$${value.toFixed(4)}`;
}

function duration(value: number): string {
  return value >= 1000
    ? `${(value / 1000).toFixed(2)} s`
    : `${value.toFixed(1)} ms`;
}

function memoryLabel(
  config: OptimizationCandidate["memory_configuration"],
): string {
  return (
    [
      `Validate ${config.validate}`,
      `Resize ${config.resize}`,
      `Watermark ${config.watermark}`,
      `Store ${config.store}`,
    ].join(" / ") + " MB"
  );
}

export default function BudgetOptimizer({
  imageSize,
  monthlyImages,
  onMonthlyImagesChange,
  coldStartMode,
  autoRunKey,
}: Props) {
  const [budget, setBudget] = useState("2.00");
  const [monthlyImagesInput, setMonthlyImagesInput] = useState(
    String(monthlyImages),
  );
  const [objective, setObjective] =
    useState<OptimizationRequest["objective"]>("fastest_within_budget");
  const [latencyTarget, setLatencyTarget] = useState("1200");
  const [result, setResult] = useState<OptimizationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleOptimize(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();

    const parsedBudget = Number(budget);
    const parsedLatency = Number(latencyTarget);

    if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
      setError("Enter a valid monthly budget greater than zero.");
      return;
    }

    if (
      !Number.isInteger(monthlyImages) ||
      monthlyImages < 1 ||
      monthlyImages > 1_000_000
    ) {
      setError("Enter between 1 and 1,000,000 images per month.");
      return;
    }

    if (
      objective === "cheapest_under_latency" &&
      (!Number.isFinite(parsedLatency) || parsedLatency <= 0)
    ) {
      setError("Enter a valid workflow latency target greater than zero.");
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    const request: OptimizationRequest = {
      image_size: imageSize,
      monthly_images: monthlyImages,
      cold_start_mode: coldStartMode,
      monthly_budget_usd: parsedBudget,
      objective,
      ...(objective === "cheapest_under_latency"
        ? { max_workflow_latency_ms: parsedLatency }
        : {}),
    };

    try {
      const response = await optimizeUnderBudget(request);
      setResult(response);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to optimize this workload.",
      );
    } finally {
      setLoading(false);
    }
  }

  const recommendation = result?.recommended_configuration;
  const selectedObjective = OBJECTIVE_OPTIONS.find(
    (option) => option.value === objective,
  );

  useEffect(() => {
    setResult(null);
    setError(null);
    if (autoRunKey) void handleOptimize();
  }, [imageSize, monthlyImages, coldStartMode, autoRunKey]);

  return (
    <section className="budget-optimizer">
      <div className="budget-optimizer-heading">
        <div>
          <div className="budget-optimizer-eyebrow">RESOURCE OPTIMIZATION</div>
          <h2>Budget and performance optimizer</h2>
          <p>
            Compare all 24 experimentally supported Lambda memory
            configurations against your image volume, budget, and performance
            objective.
          </p>
        </div>
        <Wallet size={23} />
      </div>

      <form className="budget-optimizer-form" onSubmit={handleOptimize}>
        <div className="budget-optimizer-field">
          <label htmlFor="monthly-budget">Maximum monthly budget (USD)</label>
          <div className="budget-optimizer-input-wrap">
            <span>$</span>
            <input
              id="monthly-budget"
              type="number"
              min="0.0001"
              max="1000000"
              step="0.01"
              value={budget}
              onChange={(event) => {
                setBudget(event.target.value);
                setResult(null);
                setError(null);
              }}
              required
            />
          </div>
        </div>

        <div className="budget-optimizer-field">
          <label htmlFor="optimizer-monthly-images">
            Images to process per month
          </label>
          <input
            id="optimizer-monthly-images"
            className="budget-optimizer-control"
            type="number"
            min="1"
            max="1000000"
            step="1"
            value={monthlyImagesInput}
            onChange={(event) => {
              const value = event.target.value;
              setMonthlyImagesInput(value);
              const parsed = value.trim() === "" ? 0 : Number(value);
              onMonthlyImagesChange(Number.isFinite(parsed) ? parsed : 0);
              setResult(null);
              setError(null);
            }}
            required
          />
          <span className="budget-optimizer-field-note">
            The current pipeline processes one image per workflow execution.
          </span>
        </div>

        <div className="budget-optimizer-field">
          <label htmlFor="optimization-objective">Optimization objective</label>
          <select
            id="optimization-objective"
            className="budget-optimizer-control"
            value={objective}
            onChange={(event) => {
              setObjective(
                event.target.value as OptimizationRequest["objective"],
              );
              setResult(null);
              setError(null);
            }}
          >
            {OBJECTIVE_OPTIONS.map((option) => (
              <option value={option.value} key={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>

        {objective === "cheapest_under_latency" && (
          <div className="budget-optimizer-field">
            <label htmlFor="latency-target">
              Maximum workflow latency (milliseconds)
            </label>
            <input
              id="latency-target"
              className="budget-optimizer-control"
              type="number"
              min="1"
              max="60000"
              step="1"
              value={latencyTarget}
              onChange={(event) => {
                setLatencyTarget(event.target.value);
                setResult(null);
                setError(null);
              }}
              required
            />
          </div>
        )}

        <div className="budget-optimizer-workload">
          <span>
            <strong>{monthlyImages.toLocaleString()}</strong> workflow executions / month
          </span>
          <span>
            Images per workflow: <strong>1</strong> (fixed)
          </span>
          <span>Image sample: <strong>{imageSize}</strong></span>
          <span>
            Cold-start assumption: <strong>{coldStartMode.replace("_", " ")}</strong>
          </span>
        </div>

        {selectedObjective && (
          <p className="budget-optimizer-objective-note">
            {selectedObjective.description}
          </p>
        )}

        <button
          type="submit"
          className="budget-optimizer-submit"
          disabled={
            loading ||
            !Number.isInteger(monthlyImages) ||
            monthlyImages < 1 ||
            monthlyImages > 1_000_000
          }
        >
          {loading ? (
            <LoaderCircle size={17} className="estimator-spinner" />
          ) : (
            <ArrowDownUp size={17} />
          )}
          {loading ? "Evaluating 24 configurations" : "Optimize workload"}
        </button>
      </form>

      {error && (
        <div className="estimator-error" role="alert">
          <CircleAlert size={18} />
          {error}
        </div>
      )}

      {result && (
        <div className="budget-optimizer-results">
          <div className="budget-optimizer-summary">
            <div>
              <span>Measured configurations evaluated</span>
              <strong>{result.evaluated_configurations}</strong>
            </div>
            <div>
              <span>Meet selected constraints</span>
              <strong>{result.feasible_configuration_count}</strong>
            </div>
            <div>
              <span>Pareto-optimal options</span>
              <strong>{result.pareto_frontier.length}</strong>
            </div>
          </div>

          {recommendation ? (
            <div className="budget-recommendation">
              <div className="budget-recommendation-title">
                <BadgeCheck size={20} />
                <div>
                  <h3>Recommended configuration</h3>
                  <span>{result.objective}</span>
                </div>
              </div>

              <div className="budget-recommendation-config">
                {memoryLabel(recommendation.memory_configuration)}
              </div>

              <div className="budget-recommendation-metrics">
                <div>
                  <span>Predicted workflow latency</span>
                  <strong>{duration(recommendation.predicted_workflow_ms)}</strong>
                </div>
                <div>
                  <span>Estimated monthly cost</span>
                  <strong>
                    {money(recommendation.estimated_monthly_cost_usd)}
                  </strong>
                </div>
                <div>
                  <span>Budget remaining</span>
                  <strong>
                    {money(
                      result.input.monthly_budget_usd -
                        recommendation.estimated_monthly_cost_usd,
                    )}
                  </strong>
                </div>
              </div>

              <div className="budget-cost-breakdown">
                <div>
                  <span>Lambda</span>
                  <strong>{money(recommendation.monthly_lambda_cost_usd)}</strong>
                </div>
                <div>
                  <span>Step Functions</span>
                  <strong>
                    {money(recommendation.monthly_step_functions_cost_usd)}
                  </strong>
                </div>
                {recommendation.balanced_score !== undefined && (
                  <div>
                    <span>Balanced score (lower is better)</span>
                    <strong>{recommendation.balanced_score.toFixed(4)}</strong>
                  </div>
                )}
              </div>

              <p className="estimator-field-note">
                {result.selection_explanation}
              </p>
            </div>
          ) : (
            <div className="budget-no-feasible">
              <CircleAlert size={20} />
              <div>
                <h3>No configuration satisfies the selected constraints</h3>
                <p>{result.selection_explanation}</p>
                <p>
                  The cheapest evaluated configuration costs{" "}
                  {money(
                    result.cheapest_overall_configuration
                      .estimated_monthly_cost_usd,
                  )}{" "}
                  per month and has a predicted workflow latency of{" "}
                  {duration(
                    result.cheapest_overall_configuration.predicted_workflow_ms,
                  )}
                  .
                </p>
              </div>
            </div>
          )}

          {result.recommended_configuration &&
            result.cheapest_feasible_configuration && (
              <div className="budget-comparison">
                <h3>Recommended versus cheapest feasible</h3>
                <div>
                  <span>Recommended</span>
                  <strong>
                    {duration(
                      result.recommended_configuration.predicted_workflow_ms,
                    )}
                  </strong>
                  <small>
                    {money(
                      result.recommended_configuration
                        .estimated_monthly_cost_usd,
                    )}
                    /month
                  </small>
                </div>
                <div>
                  <span>Cheapest feasible</span>
                  <strong>
                    {duration(
                      result.cheapest_feasible_configuration
                        .predicted_workflow_ms,
                    )}
                  </strong>
                  <small>
                    {money(
                      result.cheapest_feasible_configuration
                        .estimated_monthly_cost_usd,
                    )}
                    /month
                  </small>
                </div>
              </div>
            )}

          {result.pareto_frontier.length > 0 && (
            <div className="budget-frontier">
              <div className="budget-frontier-heading">
                <h3>Pareto-optimal configurations</h3>
                <span>
                  No listed option is both faster and cheaper than another
                  listed option.
                </span>
              </div>

              <div className="estimator-table-wrap">
                <table className="estimator-table">
                  <thead>
                    <tr>
                      <th>Memory configuration</th>
                      <th>Latency</th>
                      <th>Monthly cost</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.pareto_frontier.map((candidate, index) => {
                      const isRecommended =
                        recommendation &&
                        JSON.stringify(candidate.memory_configuration) ===
                          JSON.stringify(recommendation.memory_configuration);

                      return (
                        <tr
                          key={[
                            candidate.memory_configuration.validate,
                            candidate.memory_configuration.resize,
                            candidate.memory_configuration.watermark,
                            candidate.memory_configuration.store,
                            index,
                          ].join("-")}
                        >
                          <td>
                            {memoryLabel(candidate.memory_configuration)}
                            {isRecommended && (
                              <span className="budget-recommended-tag">
                                Recommended
                              </span>
                            )}
                          </td>
                          <td>{duration(candidate.predicted_workflow_ms)}</td>
                          <td>{money(candidate.estimated_monthly_cost_usd)}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="budget-optimizer-assumptions">
            <h3>Optimization assumptions</h3>
            <ul>
              {result.assumptions.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
