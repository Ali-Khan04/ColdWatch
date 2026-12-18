# ColdWatch Workflow-Time Model Validation

## Validation design
- Method: leave-one-execution-out holdout.
- Dataset: historical baseline configuration only.
- Baseline: Validate 256 MB, Resize 512 MB, Watermark 512 MB, Store 512 MB.
- Cold-start evidence: executions with any Lambda REPORT containing Init Duration were excluded.
- Per-function predictions: median duration from other non-init-reported executions of the same image.
- Orchestration prediction: median non-negative orchestration residual from all other eligible workflows.
- Images with fewer than two eligible executions were excluded: dataset/jpg/jpg_001.jpg.
- Eligible held-out workflows: 73.
- Eligible images: 36.

## Workflow-time validation metrics
 n    MAE_ms   RMSE_ms  MAPE_percent       R2  mean_actual_ms  mean_predicted_ms
73 66.061507 84.386026      5.523759 0.578923     1184.616438        1174.234658

## Per-function duration diagnostics
            function_name  n    MAE_ms   RMSE_ms  MAPE_percent        R2  mean_actual_ms  mean_predicted_ms
 coldwatch-validate-image 73 16.686986 20.908110     14.647237 -1.412060      113.162329         113.162329
   coldwatch-resize-image 73 28.126164 34.815830      9.673267  0.885173      303.244384         303.244384
coldwatch-watermark-image 73 20.098082 24.278389     13.127751 -0.266942      152.205205         152.205205
    coldwatch-store-image 73 15.437397 40.783002     18.772154 -1.061667       71.348219          71.348219

## Interpretation
MAE is the average absolute prediction error in milliseconds. RMSE penalizes larger errors more heavily. MAPE expresses average absolute error as a percentage of actual workflow duration. R-squared describes explained variance and can be negative when predictions perform worse than the mean baseline.

This is a small repeated-measurement dataset. Results describe predictive performance for the measured baseline images and configuration, not unseen image distributions or untested memory configurations. Since only repeated executions of the same image are used for per-image predictions, this validation assesses repeatability more directly than generalization to new images.
