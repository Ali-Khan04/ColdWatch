"use client";

import { useState, type FormEvent } from "react";
import {
  ArrowDownUp,
  BadgeCheck,
  Calculator,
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
  imagesPerWorkload: number;
  monthlyWorkloads: number;
  coldStartMode: OptimizationRequest["cold_start_mode"];
};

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
  imagesPerWorkload,
  monthlyWorkloads,
  coldStartMode,
}: Props) {
  const [budget, setBudget] = useState("2.00");

  const [result, setResult] = useState<OptimizationResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleOptimize(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const parsedBudget = Number(budget);

    if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
      setError("Enter a valid monthly budget greater than zero.");
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    const request: OptimizationRequest = {
      image_size: imageSize,
      images_per_workload: imagesPerWorkload,
      monthly_workloads: monthlyWorkloads,
      cold_start_mode: coldStartMode,
      monthly_budget_usd: parsedBudget,
    };

    try {
      const response = await optimizeUnderBudget(request);
      setResult(response);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to optimize this configuration.",
      );
    } finally {
      setLoading(false);
    }
  }

  const recommendation = result?.recommended_configuration;

  return (
    <section className="budget-optimizer">
      <div className="budget-optimizer-heading">
        <div>
          <div className="budget-optimizer-eyebrow">RESOURCE OPTIMIZATION</div>

          <h2>Budget-constrained optimization</h2>

          <p>
            Find the fastest experimentally supported Lambda memory
            configuration within your monthly budget.
          </p>
        </div>

        <Wallet size={23} />
      </div>

      <form className="budget-optimizer-form" onSubmit={handleOptimize}>
        <div className="budget-optimizer-budget">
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

        <div className="budget-optimizer-workload">
          <span>
            {imageSize} image · {imagesPerWorkload} image(s) per workload
          </span>

          <span>{monthlyWorkloads.toLocaleString()} workloads / month</span>
        </div>

        <button
          type="submit"
          className="estimator-submit budget-optimizer-button"
          disabled={loading}
        >
          {loading ? (
            <LoaderCircle size={17} className="estimator-spinner" />
          ) : (
            <ArrowDownUp size={17} />
          )}

          {loading
            ? "Evaluating 24 configurations"
            : "Find optimal configuration"}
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
              <span>Configurations evaluated</span>
              <strong>{result.evaluated_configurations}</strong>
            </div>

            <div>
              <span>Within budget</span>
              <strong>{result.feasible_configuration_count}</strong>
            </div>

            <div>
              <span>Feasible Pareto options</span>
              <strong>{result.pareto_frontier.length}</strong>
            </div>
          </div>

          {recommendation ? (
            <div className="budget-recommendation">
              <div className="budget-recommendation-title">
                <BadgeCheck size={20} />

                <div>
                  <h3>Recommended configuration</h3>
                  <span>Fastest configuration within your budget</span>
                </div>
              </div>

              <div className="budget-recommendation-config">
                {memoryLabel(recommendation.memory_configuration)}
              </div>

              <div className="budget-recommendation-metrics">
                <div>
                  <span>Predicted workflow latency</span>

                  <strong>
                    {duration(recommendation.predicted_workflow_ms)}
                  </strong>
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
                  <strong>
                    {money(recommendation.monthly_lambda_cost_usd)}
                  </strong>
                </div>

                <div>
                  <span>Step Functions</span>
                  <strong>
                    {money(recommendation.monthly_step_functions_cost_usd)}
                  </strong>
                </div>
              </div>
            </div>
          ) : (
            <div className="budget-no-feasible">
              <CircleAlert size={20} />

              <div>
                <h3>No configuration satisfies this budget</h3>

                <p>
                  The cheapest evaluated configuration costs{" "}
                  {money(
                    result.cheapest_overall_configuration
                      .estimated_monthly_cost_usd,
                  )}{" "}
                  per month.
                </p>

                <p>
                  Increase your budget to at least this amount to make a
                  configuration feasible.
                </p>
              </div>
            </div>
          )}

          {result.cheapest_feasible_configuration && (
            <div className="budget-comparison">
              <h3>Fastest versus cheapest feasible</h3>

              <div>
                <span>Fastest</span>

                <strong>
                  {duration(
                    result.recommended_configuration!.predicted_workflow_ms,
                  )}
                </strong>

                <small>
                  {money(
                    result.recommended_configuration!
                      .estimated_monthly_cost_usd,
                  )}
                  /month
                </small>
              </div>

              <div>
                <span>Cheapest</span>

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
