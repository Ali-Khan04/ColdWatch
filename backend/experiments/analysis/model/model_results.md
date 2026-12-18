# ColdWatch Analytical Model — Complete-Case Version

## Data basis
- Successful workflow executions in source CSV: 154
- Lambda records in source CSV: 616
- Lambda records without a reported Init Duration used for ordinary-duration estimates: 583
- Images with direct measurements for every function and every supported memory setting: 3
- Memory configurations evaluated: 24
- Fallback estimates in optimizer: 0

## Memory optimization (matched-image comparison)
The optimizer compares all 24 configurations on the same 3 images.
Every function/memory/image estimate comes from direct measurements; no global-average fallback is used.

### Fastest predicted configuration
coldwatch-validate-image_memory_mb                  512.000000
coldwatch-resize-image_memory_mb                    512.000000
coldwatch-watermark-image_memory_mb                 512.000000
coldwatch-store-image_memory_mb                     512.000000
predicted_workflow_ms_mean                         1106.383333
predicted_workflow_ms_median                       1149.065000
estimated_lambda_cost_usd_per_execution_mean          0.000005
estimated_step_functions_cost_usd_per_execution       0.000100
estimated_total_cost_usd_per_execution_mean           0.000105
estimated_monthly_cost_usd                            1.054028
directly_measured_images                              3.000000
fallback_estimates_used                               0.000000

### Lowest estimated cost configuration
coldwatch-validate-image_memory_mb                  256.000000
coldwatch-resize-image_memory_mb                    384.000000
coldwatch-watermark-image_memory_mb                 384.000000
coldwatch-store-image_memory_mb                     384.000000
predicted_workflow_ms_mean                         1273.975000
predicted_workflow_ms_median                       1325.865000
estimated_lambda_cost_usd_per_execution_mean          0.000005
estimated_step_functions_cost_usd_per_execution       0.000100
estimated_total_cost_usd_per_execution_mean           0.000105
estimated_monthly_cost_usd                            1.050636
directly_measured_images                              3.000000
fallback_estimates_used                               0.000000

## Dataset-wide measured baseline
This result uses the directly measured baseline configuration on the full dataset.
                                                configuration  images_evaluated  workflow_duration_mean_ms  workflow_duration_median_ms  lambda_cost_mean_usd  step_functions_cost_usd  total_cost_mean_usd  estimated_monthly_cost_usd
Validate=256MB | Resize=512MB | Watermark=512MB | Store=512MB                37                1198.153649                      1198.64              0.000006                   0.0001             0.000106                    1.056562

## Orchestration overhead
- Median residual: 555.93 ms
- Mean residual: 560.21 ms
- Residual is workflow elapsed time minus the sum of the four Lambda handler Duration values, for executions with four non-init-reported Lambda records and common-image inputs.

## Interpretation and limitations
- The memory optimizer is a matched-image comparison over the common subset, not a claim that all 37 images were measured at every memory setting.
- Dataset-wide results are reported separately for the fully measured baseline configuration.
- `no_init_reported` means no Init Duration appeared in the REPORT record; it does not prove that the invocation was warm.
- The model uses per-image median handler duration and billed duration across repetitions.
- Workflow time is predicted as the sum of four function durations plus the median measured orchestration residual.
- The 24 combinations are analytical predictions, not 24 end-to-end configurations run on AWS.
- Cost uses measured median billed durations, Lambda request charges, and the configured Step Functions transition count.
- Excludes S3, CloudWatch Logs, data transfer, taxes, free-tier credits, and account-specific discounts.
- Prices are configurable and default to first-tier us-east-1 x86 on-demand list rates.

## Pricing references
- Lambda: https://aws.amazon.com/lambda/pricing/
- Step Functions: https://aws.amazon.com/step-functions/pricing/
