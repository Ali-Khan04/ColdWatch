"use client";

import { useCallback, useEffect, useState } from "react";
import { Cloud, LoaderCircle, RefreshCw } from "lucide-react";
import {
  fetchCostValidation,
  type CostValidationResponse,
} from "@/lib/api";

function money(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `$${value.toFixed(8)}`;
}

function percentage(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  return `${value.toFixed(2)}%`;
}

export default function CostValidationPanel() {
  const [data, setData] = useState<CostValidationResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await fetchCostValidation();
      setData(result);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load AWS cost-validation data.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const predicted = data?.predicted_model_cost_usd;
  const actual = data?.aws_cost_explorer_unblended_cost_usd;
  const errorPercent = data?.absolute_percentage_error_vs_model_percent?.total;
  const isAvailable = data?.status === "available";

  return (
    <section className="estimator-result-section" aria-live="polite">
      <div className="estimator-result-heading">
        <div>
          <h3>AWS cost validation</h3>
          <span>Analytical prediction compared with AWS Cost Explorer</span>
        </div>
        <button
          type="button"
          className="estimator-submit"
          onClick={() => void refresh()}
          disabled={loading}
          style={{ width: "auto", margin: 0 }}
        >
          {loading ? (
            <LoaderCircle size={16} className="estimator-spinner" />
          ) : (
            <RefreshCw size={16} />
          )}
          Refresh
        </button>
      </div>

      <div className="estimator-notice">
        <Cloud size={19} />
        <p>
          {loading
            ? "Checking the latest published AWS cost report…"
            : error
              ? error
              : data?.message ?? "No cost-validation data has been published yet."}
        </p>
      </div>

      {data && (
        <>
          <div className="estimator-secondary-results">
            <div>
              <span>Predicted tagged-workflow cost</span>
              <strong>{money(predicted?.total)}</strong>
              <small>Model estimate for the report period</small>
            </div>
            <div>
              <span>Actual AWS cost</span>
              <strong>{isAvailable ? money(actual?.total_tagged) : "Pending"}</strong>
              <small>
                {isAvailable ? "Cost Explorer unblended cost" : "Waiting for tagged Cost Explorer data"}
              </small>
            </div>
            <div>
              <span>Absolute percentage error</span>
              <strong>{isAvailable ? percentage(errorPercent) : "Pending"}</strong>
              <small>Actual versus model prediction</small>
            </div>
          </div>

          <div className="estimator-result-section">
            <div className="estimator-result-heading">
              <h3>Service cost comparison</h3>
              <span>USD</span>
            </div>
            <div className="estimator-table-wrap">
              <table className="estimator-table">
                <thead>
                  <tr>
                    <th>Service</th>
                    <th>Predicted</th>
                    <th>Actual</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>AWS Lambda</td>
                    <td>{money(predicted?.lambda)}</td>
                    <td>{isAvailable ? money(actual?.lambda) : "Pending"}</td>
                  </tr>
                  <tr>
                    <td>Step Functions</td>
                    <td>{money(predicted?.step_functions)}</td>
                    <td>{isAvailable ? money(actual?.step_functions) : "Pending"}</td>
                  </tr>
                  <tr>
                    <td><strong>Total tagged workflow cost</strong></td>
                    <td><strong>{money(predicted?.total)}</strong></td>
                    <td><strong>{isAvailable ? money(actual?.total_tagged) : "Pending"}</strong></td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div className="estimator-muted-line">
            {data.workload
              ? `${data.workload.workflow_executions.toLocaleString()} workflow execution(s) · ${data.period?.start_inclusive ?? "—"} to ${data.period?.end_exclusive ?? "—"} (end exclusive)`
              : "No collector report has been uploaded yet."}
            {data.updated_at ? ` · Report uploaded ${new Date(data.updated_at).toLocaleString()}` : ""}
          </div>
          <p className="estimator-muted-line">
            Actual cost is shown only when the collector report contains Cost Explorer usage rows. A pending value is not a zero-dollar charge. S3, CloudWatch Logs, data transfer, taxes and other excluded services are outside this model comparison.
          </p>
        </>
      )}
    </section>
  );
}
