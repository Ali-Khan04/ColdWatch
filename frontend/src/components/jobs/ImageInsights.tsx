"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { findJobImage, saveActiveImage, type ActiveImage } from "@/lib/activeImage";
import {
  estimateWorkload,
  optimizeUnderBudget,
  type EstimatorResponse,
  type OptimizationResponse,
} from "@/lib/api";

export default function ImageInsights({ jobId }: { jobId: string }) {
  const [image, setImage] = useState<ActiveImage | null>(null);
  const [estimate, setEstimate] = useState<EstimatorResponse | null>(null);
  const [best, setBest] = useState<OptimizationResponse | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const found = findJobImage(jobId);
    setImage(found);
    if (!found) return;
    saveActiveImage(found);
    const common = { image_size: found.sizeClass, cold_start_mode: "observed_mix" as const };
    estimateWorkload({
      ...common,
      memory_configuration: { validate: 512, resize: 512, watermark: 512, store: 512 },
      images_per_workload: 1,
      monthly_workloads: 10000,
    }).then(setEstimate, () => setError("The estimate could not be loaded."));
    optimizeUnderBudget({
      ...common,
      monthly_images: 10000,
      monthly_budget_usd: 2,
      objective: "balanced",
    }).then(setBest, () => setError("The optimizer result could not be loaded."));
  }, [jobId]);

  const pick = best?.recommended_configuration;
  const m = pick?.memory_configuration;

  return (
    <section className="panel side-panel" style={{ marginTop: 20 }}>
      <h2>Analysis for this image</h2>
      {!image ? (
        <p>
          Image details for this job are not saved in this browser. Choose the image in the{" "}
          <Link href="/estimator">estimator</Link> or <Link href="/optimizer">optimizer</Link>.
        </p>
      ) : (
        <>
          <p>
            {image.name} · {image.sizeKb.toFixed(1)} KB · {image.sizeClass} sample. Analytical
            predictions for 10,000 images a month.
          </p>
          <div className="object-field">
            <span>Estimator (512 MB each)</span>
            <strong>
              {estimate
                ? `${(estimate.predictions.selected_workflow_ms / 1000).toFixed(2)} s · $${estimate.costs.estimated_monthly_cost_usd.toFixed(2)}/month`
                : "Calculating..."}
            </strong>
          </div>
          <div className="object-field">
            <span>Optimizer (balanced, $2 budget)</span>
            <strong>
              {!best
                ? "Calculating..."
                : pick && m
                  ? `${m.validate}/${m.resize}/${m.watermark}/${m.store} MB · ${(pick.predicted_workflow_ms / 1000).toFixed(2)} s · $${pick.estimated_monthly_cost_usd.toFixed(2)}/month`
                  : "No configuration fits this budget"}
            </strong>
          </div>
          {error && <p role="alert">{error}</p>}
          <p>
            <Link href="/estimator">Open estimator</Link> · <Link href="/optimizer">Open optimizer</Link> ·{" "}
            <Link href="/validator">Open validator</Link>
          </p>
        </>
      )}
    </section>
  );
}
