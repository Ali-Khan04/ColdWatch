"use client";

import { useState } from "react";
import { useActiveImage, type SizeClass } from "@/lib/activeImage";
import type { OptimizationRequest } from "@/lib/api";
import BudgetOptimizer from "./BudgetOptimizer";
import ImageSourceBar from "./ImageSourceBar";

export default function OptimizerPage() {
  const [image, setImage] = useActiveImage();
  const [manualSize, setManualSize] = useState<SizeClass>("medium");
  const [monthlyImages, setMonthlyImages] = useState(10000);
  const [mode, setMode] = useState<OptimizationRequest["cold_start_mode"]>("observed_mix");

  return (
    <main className="route-container estimator-container">
      <div className="route-heading">
        <div>
          <div className="route-breadcrumb">Workspace / Cost optimizer</div>
          <h1>Cost optimizer</h1>
          <p>Find a Lambda memory configuration for your image and budget.</p>
        </div>
      </div>

      <ImageSourceBar image={image} onChange={setImage} />

      <div className="estimator-memory-grid">
        <label className="estimator-field">
          <span>Image size</span>
          <select
            className="estimator-control"
            value={image?.sizeClass ?? manualSize}
            disabled={!!image}
            onChange={(e) => setManualSize(e.target.value as SizeClass)}
          >
            <option value="small">Small</option>
            <option value="medium">Medium</option>
            <option value="large">Large</option>
          </select>
        </label>
        <label className="estimator-field">
          <span>Cold-start mode</span>
          <select
            className="estimator-control"
            value={mode}
            onChange={(e) => setMode(e.target.value as typeof mode)}
          >
            <option value="observed_mix">Realistic observed mix</option>
            <option value="warm">Warm only</option>
            <option value="cold">Cold start</option>
          </select>
        </label>
      </div>

      <BudgetOptimizer
        imageSize={image?.sizeClass ?? manualSize}
        monthlyImages={monthlyImages}
        onMonthlyImagesChange={setMonthlyImages}
        coldStartMode={mode}
        autoRunKey={image ? `${image.name}:${image.sizeKb}` : undefined}
      />
    </main>
  );
}
