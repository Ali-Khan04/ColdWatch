# ColdWatch Cold-Start Analysis

## Evidence
- Successful workflows analyzed: 154
- Workflows with at least one reported Init Duration: 12
- Lambda invocations with reported Init Duration: 33
- Lambda invocations without reported Init Duration are not assumed to be warm.

## Initialization duration by function and memory
            function_name  memory_size_mb  init_observations  mean_init_ms  median_init_ms  std_init_ms  min_init_ms  max_init_ms  mean_handler_duration_ms  mean_billed_duration_ms
   coldwatch-resize-image           384.0                  1    601.110000         601.110          NaN       601.11       601.11                841.300000              1443.000000
   coldwatch-resize-image           512.0                  6    703.753333         627.580   202.542947       600.58      1115.65                648.276667              1352.333333
    coldwatch-store-image           384.0                  2    497.315000         497.315    28.093352       477.45       517.18                 98.430000               596.000000
    coldwatch-store-image           512.0                  7    494.624286         502.600    60.275183       412.40       588.60                 87.624286               582.714286
 coldwatch-validate-image           256.0                  2    532.015000         532.015     6.597306       527.35       536.68                159.955000               692.500000
 coldwatch-validate-image           384.0                  2    534.240000         534.240    38.325188       507.14       561.34                106.185000               640.500000
 coldwatch-validate-image           512.0                  3    468.743333         511.770    79.370504       377.15       517.31                 74.850000               544.000000
coldwatch-watermark-image           384.0                  2    648.800000         648.800     6.420530       644.26       653.34                736.320000              1385.500000
coldwatch-watermark-image           512.0                  8    655.158750         657.960   100.313861       519.62       856.05                563.487500              1219.250000

## Workflow-level cold-start summary
 workflows_with_reported_init  all_workflows  reported_init_function_invocations  mean_reported_init_functions_per_cold_workflow  mean_sum_reported_init_ms  median_sum_reported_init_ms  mean_workflow_duration_ms  median_workflow_duration_ms  mean_workflow_residual_ms  median_workflow_residual_ms
                           12            154                                  33                                            2.75                1613.186667                      2240.08                3880.166667                       4885.5                2662.436667                     3561.835

## Warm orchestration residual
Median non-negative residual from workflows without reported Init Duration: 547.78 ms.

## Cold-start-aware model
For workflows with reported initialization, the observed initialization component is the sum of Init Duration values explicitly reported by the participating Lambda invocations.

A diagnostic prediction is calculated as:

Predicted workflow duration = sum of Lambda handler Duration + median warm orchestration residual + sum of reported Init Duration.

The difference between this prediction and observed workflow duration is retained in `cold_start_aware_workflow_predictions.csv`.

## Interpretation cautions
- Init Duration is included only when CloudWatch explicitly reported it.
- No-init-reported is not proof of a warm execution environment.
- The sample is small and heterogeneous; initialization estimates are descriptive, not stable population guarantees.
- The workflow residual may include Step Functions orchestration, service latency, scheduling, and measurement effects.
- Verify the Lambda billing semantics and AWS pricing applicable to the deployed runtime before using Init Duration in cost calculations. This script analyzes latency and does not add Init Duration to billed cost.
