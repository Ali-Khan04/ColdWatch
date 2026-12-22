"use client";

import { useCallback, useEffect, useState } from "react";
import { Cloud, LoaderCircle, RefreshCw } from "lucide-react";
import {
  fetchCostValidation,
  type CostValidationResponse,
} from "@/lib/api";

function money(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `$${value.toFixed(8)}`;
}

function percentage(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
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
      setData(await fetchCostValidation());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load AWS cost-validation data.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 30000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const latest = data?.latest_image_prediction;
  const reportPredicted = data?.predicted_model_cost_usd;
  const actual = data?.aws_cost_explorer_unblended_cost_usd;
  const errorPercent = data?.absolute_percentage_error_vs_model_percent?.total;
  const billingAvailable = data?.status === "available";
  const latestAvailable = latest?.status === "available";

  return (
    <section className="estimator-result-section" aria-live="polite">
      <div className="estimator-result-heading">
        <div>
          <h3>AWS cost validation</h3>
          <span>Live per-image prediction and aggregate AWS Cost Explorer validation</span>
        </div>
        <button
          type="button"
          className="estimator-submit"
          onClick={() => void refresh()}
          disabled={loading}
          style={{ width: "auto", margin: 0 }}
        >
          {loading ? <LoaderCircle size={16} className="estimator-spinner" /> : <RefreshCw size={16} />}
          Refresh
        </button>
      </div>

      <div className="estimator-notice">
        <Cloud size={19} />
        <p>
          {loading
            ? "Checking the latest processed image and AWS billing report…"
            : error
              ? error
              : latest?.message ?? data?.message ?? "No cost-validation data is available yet."}
        </p>
      </div>

      <div className="estimator-secondary-results">
        <div>
          <span>Latest image predicted cost</span>
          <strong>{latestAvailable ? money(latest?.predicted_cost_usd?.total) : "—"}</strong>
          <small>
            {latestAvailable ? "Analytical estimate for the latest successful image" : latest?.status === "pending" ? "Waiting for a successfully processed image" : "Latest-image prediction unavailable"}
          </small>
        </div>
        <div>
          <span>Actual AWS cost</span>
          <strong>{billingAvailable ? money(actual?.total_tagged) : "Pending"}</strong>
          <small>{billingAvailable ? "Tagged Cost Explorer cost for the report period" : "Waiting for tagged Cost Explorer data"}</small>
        </div>
        <div>
          <span>Report-period model prediction</span>
          <strong>{money(reportPredicted?.total)}</strong>
          <small>Aggregate prediction from the collector report</small>
        </div>
        <div>
          <span>Absolute percentage error</span>
          <strong>{billingAvailable ? percentage(errorPercent) : "Pending"}</strong>
          <small>Aggregate actual versus report-period prediction</small>
        </div>
      </div>

      {latestAvailable && latest && (
        <div className="estimator-result-section">
          <div className="estimator-result-heading">
            <h3>Latest processed image</h3>
            <span>{latest.filename ?? latest.job_id}</span>
          </div>
          <div className="estimator-secondary-results">
            <div>
              <span>Image metadata</span>
              <strong>{latest.image?.width && latest.image?.height ? `${latest.image.width} × ${latest.image.height}` : "Dimensions unavailable"}</strong>
              <small>{latest.image ? `${latest.image.size_kb.toFixed(2)} KB · ${latest.image.format}` : "Image metadata unavailable"}</small>
            </div>
            <div>
              <span>Matched experimental sample</span>
              <strong>{latest.model_match?.image_size ?? "—"}</strong>
              <small>{latest.model_match?.reference_filename ?? "No sample match"}</small>
            </div>
            <div>
              <span>Deployed Lambda memory</span>
              <strong>
                {latest.memory_configuration_mb
                  ? `${latest.memory_configuration_mb.validate}/${latest.memory_configuration_mb.resize}/${latest.memory_configuration_mb.watermark}/${latest.memory_configuration_mb.store} MB`
                  : "—"}
              </strong>
              <small>Validate / Resize / Watermark / Store</small>
            </div>
            <div>
              <span>Predicted workflow cost</span>
              <strong>{money(latest.predicted_cost_usd?.total)}</strong>
              <small>Lambda {money(latest.predicted_cost_usd?.lambda)} + Step Functions {money(latest.predicted_cost_usd?.step_functions)}</small>
            </div>
          </div>
          <p className="estimator-muted-line">
            Job {latest.job_id} · {latest.processed_at ? `Completed ${new Date(latest.processed_at).toLocaleString()}` : "Completion time unavailable"}
          </p>
          {(latest.assumptions ?? []).map((assumption) => (
            <p className="estimator-muted-line" key={assumption}>{assumption}</p>
          ))}
        </div>
      )}

      {latest?.status === "unavailable" && (
        <p className="estimator-muted-line">Latest-image estimate: {latest.message} {latest.detail ?? ""}</p>
      )}

      <div className="estimator-result-section">
        <div className="estimator-result-heading">
          <h3>Billing-period service cost comparison</h3>
          <span>USD</span>
        </div>
        <div className="estimator-table-wrap">
          <table className="estimator-table">
            <thead><tr><th>Service</th><th>Predicted</th><th>Actual</th></tr></thead>
            <tbody>
              <tr><td>AWS Lambda</td><td>{money(reportPredicted?.lambda)}</td><td>{billingAvailable ? money(actual?.lambda) : "Pending"}</td></tr>
              <tr><td>Step Functions</td><td>{money(reportPredicted?.step_functions)}</td><td>{billingAvailable ? money(actual?.step_functions) : "Pending"}</td></tr>
              <tr>
                <td><strong>Total tagged workflow cost</strong></td>
                <td><strong>{money(reportPredicted?.total)}</strong></td>
                <td><strong>{billingAvailable ? money(actual?.total_tagged) : "Pending"}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <p className="estimator-muted-line">
        {data?.workload
          ? `${data.workload.workflow_executions.toLocaleString()} workflow execution(s) · ${data.period?.start_inclusive ?? "—"} to ${data.period?.end_exclusive ?? "—"} (end exclusive)`
          : "No collector report has been uploaded yet."}
        {data?.updated_at ? ` · Billing report uploaded ${new Date(data.updated_at).toLocaleString()}` : ""}
        {" · Latest-image prediction refreshes every 30 seconds."}
      </p>
      <p className="estimator-muted-line">
        The latest-image prediction is a sample-based analytical estimate, not an individually measured AWS charge. Actual Cost Explorer data is period-aggregated, so the percentage error applies to the collector report period, not to the latest individual image. A pending actual value is not a zero-dollar charge. S3, CloudWatch Logs, data transfer, taxes and other excluded services remain outside the model.
      </p>
    </section>
  );
}
