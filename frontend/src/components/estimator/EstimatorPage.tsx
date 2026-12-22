"use client";

import { useState, type FormEvent } from "react";
import BudgetOptimizer from "./BudgetOptimizer";
import { Calculator, CircleAlert, Clock3, LoaderCircle } from "lucide-react";

import {
  estimateWorkload,
  type EstimatorRequest,
  type EstimatorResponse,
} from "@/lib/api";

const DEFAULT_MEMORY: EstimatorRequest["memory_configuration"] = {
  validate: 512,
  resize: 512,
  watermark: 512,
  store: 512,
};

const MEMORY_FIELDS = [
  {
    key: "validate",
    label: "Validate image",
    options: [256, 384, 512],
  },
  {
    key: "resize",
    label: "Resize image",
    options: [384, 512],
  },
  {
    key: "watermark",
    label: "Watermark image",
    options: [384, 512],
  },
  {
    key: "store",
    label: "Store image",
    options: [384, 512],
  },
] as const;

const COLD_START_LABELS = {
  warm: "Warm-only estimate",
  observed_mix: "Realistic observed mix",
  cold: "Cold-start scenario",
};

function formatDuration(milliseconds: number): string {
  return milliseconds >= 1000
    ? `${(milliseconds / 1000).toFixed(2)} s`
    : `${milliseconds.toFixed(0)} ms`;
}

function formatCost(value: number, precise = false): string {
  return precise ? `$${value.toFixed(8)}` : `$${value.toFixed(2)}`;
}

export default function EstimatorPage() {
  const [imageSize, setImageSize] =
    useState<EstimatorRequest["image_size"]>("medium");

  const [memory, setMemory] = useState(DEFAULT_MEMORY);

  const [imagesPerWorkload, setImagesPerWorkload] = useState(1);

  const [monthlyWorkloads, setMonthlyWorkloads] = useState(10000);

  const [coldStartMode, setColdStartMode] =
    useState<EstimatorRequest["cold_start_mode"]>("observed_mix");

  const [result, setResult] = useState<EstimatorResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function clearResult() {
    setResult(null);
    setError(null);
  }

  function updateMemory(
    key: keyof EstimatorRequest["memory_configuration"],
    value: number,
  ) {
    setMemory((current) => ({
      ...current,
      [key]: value,
    }));

    clearResult();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    setLoading(true);
    setError(null);

    const request: EstimatorRequest = {
      image_size: imageSize,
      memory_configuration: memory,
      images_per_workload: imagesPerWorkload,
      monthly_workloads: monthlyWorkloads,
      cold_start_mode: coldStartMode,
    };

    try {
      const prediction = await estimateWorkload(request);
      setResult(prediction);
    } catch (err) {
      setResult(null);

      setError(
        err instanceof Error
          ? err.message
          : "Unable to calculate the estimate.",
      );
    } finally {
      setLoading(false);
    }
  }

  const imageDescription = {
    small: "jpeg_004.jpeg · 57.56 KB · 960 × 1280",
    medium: "png_015.png · 240.68 KB · 389 × 449",
    large: "png_017.png · 1,170.12 KB · 1139 × 705",
  }[imageSize];

  const selectedModeLabel = result
    ? COLD_START_LABELS[result.input.cold_start_mode]
    : COLD_START_LABELS[coldStartMode];

  return (
    <main className="route-container estimator-container">
      <div className="route-heading">
        <div>
          <div className="route-breadcrumb">
            Workspace / Performance estimator
          </div>

          <h1>Performance and cost estimator</h1>

          <p>
            Explore expected workflow latency and AWS cost using
            ColdWatch&apos;s measured image and Lambda experiments.
          </p>
        </div>
      </div>

      <div className="estimator-notice">
        <Calculator size={19} />

        <p>
          Estimates are based on three representative images and 24 measured
          memory configurations. They are analytical predictions, not live AWS
          benchmarks.
        </p>
      </div>

      <div className="estimator-layout">
        <form className="estimator-form" onSubmit={handleSubmit}>
          <div className="estimator-section-heading">
            <div>
              <h2>Workload configuration</h2>

              <p>Choose the image sample and AWS resource settings.</p>
            </div>
          </div>

          <div className="estimator-field">
            <label htmlFor="estimator-image-size">
              Representative image size
            </label>

            <select
              id="estimator-image-size"
              className="estimator-control"
              value={imageSize}
              onChange={(event) => {
                setImageSize(
                  event.target.value as EstimatorRequest["image_size"],
                );

                clearResult();
              }}
            >
              <option value="small">Small</option>
              <option value="medium">Medium</option>
              <option value="large">Large</option>
            </select>

            <span className="estimator-field-note">{imageDescription}</span>
          </div>

          <div className="estimator-subheading">
            <h3>Lambda memory allocation</h3>

            <p>Each function can use a different supported memory setting.</p>
          </div>

          <div className="estimator-memory-grid">
            {MEMORY_FIELDS.map((field) => (
              <div className="estimator-field" key={field.key}>
                <label htmlFor={`memory-${field.key}`}>{field.label}</label>

                <select
                  id={`memory-${field.key}`}
                  className="estimator-control"
                  value={memory[field.key]}
                  onChange={(event) =>
                    updateMemory(field.key, Number(event.target.value))
                  }
                >
                  {field.options.map((option) => (
                    <option value={option} key={option}>
                      {option} MB
                    </option>
                  ))}
                </select>
              </div>
            ))}
          </div>

          <div className="estimator-input-grid">
            <div className="estimator-field">
              <label htmlFor="images-per-workload">Images per workload</label>

              <input
                id="images-per-workload"
                className="estimator-control"
                type="number"
                min="1"
                max="100"
                step="1"
                value={imagesPerWorkload}
                onChange={(event) => {
                  setImagesPerWorkload(Number(event.target.value));

                  clearResult();
                }}
              />

              <span className="estimator-field-note">
                Each image is modelled as its own workflow execution.
              </span>
            </div>

            <div className="estimator-field">
              <label htmlFor="monthly-workloads">Monthly workloads</label>

              <input
                id="monthly-workloads"
                className="estimator-control"
                type="number"
                min="1"
                max="1000000"
                step="1"
                value={monthlyWorkloads}
                onChange={(event) => {
                  setMonthlyWorkloads(Number(event.target.value));

                  clearResult();
                }}
              />

              <span className="estimator-field-note">
                Number of workload submissions per month.
              </span>
            </div>
          </div>

          <div className="estimator-field">
            <label htmlFor="cold-start-mode">Cold-start assumption</label>

            <select
              id="cold-start-mode"
              className="estimator-control"
              value={coldStartMode}
              onChange={(event) => {
                setColdStartMode(
                  event.target.value as EstimatorRequest["cold_start_mode"],
                );

                clearResult();
              }}
            >
              <option value="observed_mix">Realistic observed mix</option>

              <option value="warm">Warm-only estimate</option>

              <option value="cold">Cold-start scenario</option>
            </select>

            <span className="estimator-field-note">
              The observed mix uses the historical share of workflows with a
              reported Init Duration as a proxy.
            </span>
          </div>

          <button className="estimator-submit" type="submit" disabled={loading}>
            {loading ? (
              <LoaderCircle size={17} className="estimator-spinner" />
            ) : (
              <Calculator size={17} />
            )}

            {loading ? "Calculating estimate" : "Run estimate"}
          </button>

          {error && (
            <div className="estimator-error" role="alert">
              <CircleAlert size={18} />
              <span>{error}</span>
            </div>
          )}
        </form>

        <section className="estimator-results" aria-live="polite">
          <div className="estimator-section-heading">
            <div>
              <h2>Prediction results</h2>

              <p>
                {result
                  ? selectedModeLabel
                  : "Results will appear after running the estimator."}
              </p>
            </div>

            <Clock3 size={21} />
          </div>

          {result ? (
            <>
              <div className="estimator-primary-results">
                <div>
                  <span>Estimated workflow duration</span>

                  <strong>
                    {formatDuration(result.predictions.selected_workflow_ms)}
                  </strong>

                  <small>Per image execution · {selectedModeLabel}</small>
                </div>

                <div>
                  <span>Estimated monthly cost</span>

                  <strong>
                    {formatCost(result.costs.estimated_monthly_cost_usd)}
                  </strong>

                  <small>
                    {result.costs.monthly_image_executions.toLocaleString()}{" "}
                    image executions / month
                  </small>
                </div>
              </div>

              <div className="estimator-secondary-results">
                <div>
                  <span>Cost per image</span>

                  <strong>
                    {formatCost(result.costs.total_per_image_usd, true)}
                  </strong>
                </div>

                <div>
                  <span>Sequential workload time</span>

                  <strong>
                    {formatDuration(result.predictions.selected_workload_ms)}
                  </strong>
                </div>

                <div>
                  <span>Lambda handler time</span>

                  <strong>
                    {formatDuration(result.predictions.handler_duration_ms)}
                  </strong>
                </div>
              </div>

              <div className="estimator-result-section">
                <div className="estimator-result-heading">
                  <h3>Selected image</h3>

                  <span>{result.sample_image.format}</span>
                </div>

                <p>
                  {result.sample_image.filename}
                  {" · "}
                  {result.sample_image.size_kb.toFixed(2)} KB
                  {" · "}
                  {result.sample_image.width} × {result.sample_image.height} px
                </p>
              </div>

              <div className="estimator-result-section">
                <div className="estimator-result-heading">
                  <h3>Lambda performance breakdown</h3>

                  <span>Measured medians</span>
                </div>

                <div className="estimator-table-wrap">
                  <table className="estimator-table">
                    <thead>
                      <tr>
                        <th>Function</th>
                        <th>Memory</th>
                        <th>Predicted</th>
                        <th>Billed</th>
                      </tr>
                    </thead>

                    <tbody>
                      {result.function_predictions.map((item) => (
                        <tr key={item.function_name}>
                          <td>{item.label}</td>
                          <td>{item.memory_mb} MB</td>
                          <td>{formatDuration(item.predicted_duration_ms)}</td>
                          <td>
                            {item.observed_median_billed_duration_ms.toFixed(1)}{" "}
                            ms
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <p className="estimator-muted-line">
                  Additional measured orchestration overhead:{" "}
                  {result.predictions.orchestration_overhead_ms.toFixed(2)} ms.
                </p>
              </div>

              <div className="estimator-result-section">
                <div className="estimator-result-heading">
                  <h3>Cost breakdown</h3>
                  <span>USD</span>
                </div>

                <div className="estimator-cost-row">
                  <span>Lambda compute and requests</span>

                  <strong>
                    {formatCost(result.costs.lambda_per_image_usd, true)}
                  </strong>
                </div>

                <div className="estimator-cost-row">
                  <span>Step Functions transitions</span>

                  <strong>
                    {formatCost(
                      result.costs.step_functions_per_image_usd,
                      true,
                    )}
                  </strong>
                </div>

                <div className="estimator-cost-row estimator-cost-total">
                  <span>Estimated monthly total</span>

                  <strong>
                    {formatCost(result.costs.estimated_monthly_cost_usd)}
                  </strong>
                </div>
              </div>

              <div className="estimator-result-section">
                <div className="estimator-result-heading">
                  <h3>Cold-start evidence</h3>

                  <span>
                    {(
                      result.cold_start_evidence.reported_init_workflow_share *
                      100
                    ).toFixed(1)}
                    % reported-init share
                  </span>
                </div>

                <p>
                  {result.cold_start_evidence.workflows_with_reported_init} of{" "}
                  {result.cold_start_evidence.workflows_observed} historical
                  workflows had at least one reported Init Duration. This is an
                  observed reporting share, not a guaranteed cold-start
                  probability.
                </p>

                <div className="estimator-init-list">
                  {result.cold_start_evidence.selected_memory_init_observations.map(
                    (item) => (
                      <div key={item.label}>
                        <span>
                          {item.label} · {item.memory_mb} MB (
                          {item.observations} observations)
                        </span>

                        <strong>
                          {item.median_init_ms.toFixed(1)} ms median Init
                        </strong>
                      </div>
                    ),
                  )}
                </div>

                <p className="estimator-muted-line">
                  Observed-mix adjustment: +
                  {result.cold_start_evidence.expected_init_adjustment_ms.toFixed(
                    1,
                  )}{" "}
                  ms. The full cold-start scenario uses the historical median
                  reported init sum of{" "}
                  {result.cold_start_evidence.median_reported_init_ms_when_present.toFixed(
                    1,
                  )}{" "}
                  ms.
                </p>
              </div>

              <div className="estimator-assumptions">
                <h3>Model basis and limitations</h3>

                <p>
                  {result.model_evidence.matched_experimental_images} matched
                  images · {result.model_evidence.memory_configurations_tested}{" "}
                  configurations ·{" "}
                  {result.model_evidence.workflow_overhead_observations}{" "}
                  orchestration observations.
                </p>

                <ul>
                  {result.assumptions.map((assumption) => (
                    <li key={assumption}>{assumption}</li>
                  ))}
                </ul>
              </div>
            </>
          ) : (
            <div className="estimator-empty-state">
              <Calculator size={28} />

              <h3>Configure a workload</h3>

              <p>
                The estimator will use the matching measured image sample and
                Lambda configuration to calculate latency, cold-start scenarios,
                and projected monthly cost.
              </p>
            </div>
          )}
        </section>
      </div>
      <BudgetOptimizer
        imageSize={imageSize}
        imagesPerWorkload={imagesPerWorkload}
        monthlyWorkloads={monthlyWorkloads}
        coldStartMode={coldStartMode}
      />
    </main>
  );
}
