# ColdWatch: Analytical Performance and Cost Optimization of Serverless Image Processing Workflows

ColdWatch is a sequential serverless image-processing workflow built on AWS Lambda and AWS Step Functions, together with a web application and an analytical model that estimates workflow execution time and cost for different Lambda memory configurations.

The project is based on the paper:

> Kumari A, Sahoo B, Behera RK. *Workflow aware analytical model to predict performance and cost of serverless execution.* Concurrency and Computation: Practice and Experience. 2023;e7743. doi:10.1002/cpe.7743

---

## Table of Contents

1. [Overview](#overview)
2. [Problem Statement](#problem-statement)
3. [Objectives](#objectives)
4. [Scope](#scope)
5. [System Architecture](#system-architecture)
6. [AWS Services Used](#aws-services-used)
7. [Web Application](#web-application)
8. [Experimental Methodology](#experimental-methodology)
9. [Analytical Model](#analytical-model)
10. [Results](#results)
11. [Model Validation](#model-validation)
12. [Limitations](#limitations)
13. [Project Structure](#project-structure)
14. [Security](#security)
15. [Future Work](#future-work)
16. [Reference](#reference)

---

## Overview

Serverless functions let developers run code without managing servers, but each function needs a memory setting that affects both execution time and cost. When several functions are chained into a workflow, end-to-end time also includes orchestration overhead.

ColdWatch measures a four-function image pipeline on AWS, builds an analytical model from the measurements, and uses it to estimate workflow time and cost and to compare memory configurations.

**Workflow:**

```
Input Image -> Validate Image -> Resize Image -> Watermark Image -> Store Image -> Completion
```

| Stage | Function | Purpose |
|---|---|---|
| 1 | Validate Image | Checks that the image can be processed |
| 2 | Resize Image | Resizes the image |
| 3 | Watermark Image | Applies a watermark |
| 4 | Store Image | Saves the result to Amazon S3 |

AWS Step Functions (Standard Workflows) coordinates the four Lambda functions.

---

## Problem Statement

Choosing Lambda memory sizes involves a trade-off. The fastest configuration is not necessarily the cheapest, and tuning each function independently does not capture end-to-end workflow behavior. Workflow time also includes orchestration overhead that is not part of any function's own duration.

This project investigates how measured Lambda execution characteristics can be used to build an analytical model that estimates workflow time and evaluates alternative memory configurations.

---

## Objectives

1. Implement a sequential serverless image-processing workflow with Lambda and Step Functions.
2. Measure individual function performance under different memory allocations.
3. Analyze the relationship between memory, duration, billed duration and memory utilization.
4. Develop an analytical model for end-to-end workflow time.
5. Develop a cost model covering Lambda execution and Step Functions charges.
6. Evaluate alternative memory configurations and their performance/cost trade-offs.
7. Validate predictions against observed AWS execution measurements.

---

## Scope

**In scope:** a four-function sequential workflow, memory configuration analysis, workflow-time and cost models, and a web application for running and inspecting executions.

**Out of scope for this version:** parallel branches, loops, cycles and dynamic workflow structures (the paper's other contributions).

---

## System Architecture

```
User (Next.js web app, hosted on Vercel)
        |
        v
   API Gateway
        |
        v
 API handler (Lambda, Python)
        |
        +--> S3 (uploaded and processed images)
        |
        +--> DynamoDB (execution results and history)
        |
        +--> Step Functions (Standard Workflow)
                  |
                  +--> Validate -> Resize -> Watermark -> Store  (Lambda)
                                                                   |
                                                                   v
                                                           S3 + results

CloudWatch Logs: Lambda REPORT records and execution logs
```

The browser uploads images directly to S3 using a temporary presigned URL issued by the API.

![Step Functions state machine](images/step-functions.png)

---

## AWS Services Used

| Service | Role |
|---|---|
| AWS Lambda | Runs the four processing functions (Python 3.13) and the API handler |
| AWS Step Functions | Orchestrates the sequential workflow |
| Amazon API Gateway | Exposes the application API (with CORS configuration for the web app) |
| Amazon S3 | Stores uploaded and processed images |
| Amazon DynamoDB | Stores execution results and history |
| Amazon EventBridge | Event routing (see `infrastructure/eventbridge`) |
| Amazon CloudWatch | Execution logs and REPORT records used as measurement data |
| AWS IAM | Users, roles and policies |
| AWS Cost Explorer | Tagged billing data for cost validation |

---

## Web Application

The Next.js application is deployed on Vercel. It lets a user:

- **Upload images** (JPEG or PNG) and start the Step Functions workflow.
- **View each execution**, including status, output and the time taken by each stage.
- **Browse job history.**
- **Estimate time and cost** for a chosen memory configuration and cold-start assumption.
- **Optimize memory**: fastest within budget, cheapest under a latency target, or balanced.
- **Validate cost** by comparing predictions with AWS Cost Explorer data.

Estimates come from measurements of three representative images. They are not live benchmarks, and image dimensions do not affect the estimate.

API routes include `/uploads/presign`, `/jobs`, `/jobs/{job_id}`, `/estimate`, `/optimize` and `/cost-validation`.

### Screenshots

**Execution details**

![Execution details](images/execution-details.png)

**Performance and cost estimator**

![Performance and cost estimator](images/estimator.png)

**Budget and performance optimizer**

![Budget and performance optimizer](images/optimizer.png)

**Cost validator**

![Cost validator](images/cost-validator.png)

---

## Experimental Methodology

### Dataset

37 images in three formats, with varying dimensions and file sizes. A metadata manifest records filename, format, dimensions and file size.

| Format | Number of images |
|---|---:|
| JPG | 10 |
| JPEG | 7 |
| PNG | 20 |
| **Total** | **37** |

Three representative images are used to compare memory configurations:

| Group | Image | Size (KB) | Dimensions |
|---|---|---:|---|
| Small | `jpeg_004.jpeg` | 57.56 | 960 x 1280 |
| Medium | `png_015.png` | 240.68 | 389 x 449 |
| Large | `png_017.png` | 1170.12 | 1139 x 705 |

### Data Collection

Workflows were executed through Step Functions. Lambda measurements were collected from CloudWatch REPORT records and matched to their Step Functions executions.

Collected measurements:

- Function execution duration
- Billed duration
- Allocated memory
- Maximum memory used
- Initialization duration, when reported
- End-to-end workflow duration

The dataset contains **154 successful workflow executions** and **616 Lambda invocation records**, with four records per workflow.

| Phase | Executions |
|---|---:|
| Earlier baseline and preliminary runs | 76 |
| Resize at 512 MB (includes all-512 MB runs) | 15 |
| Each of the other seven memory phases (9 x 7) | 63 |
| **Total** | **154** |

### Memory Configurations

| Function | Memory settings tested |
|---|---|
| Validate | 256 MB, 384 MB, 512 MB |
| Resize | 384 MB, 512 MB |
| Watermark | 384 MB, 512 MB |
| Store | 384 MB, 512 MB |

This gives 3 x 2 x 2 x 2 = **24 configurations**. The optimizer uses direct measurements for all required function-memory combinations on a common subset of **3 images**. The other 34 images lack measurements at every required setting, so the optimization comparison is restricted to those three.

### Initialization Handling

Invocations with a reported initialization duration were excluded from the ordinary execution-time model. A missing initialization duration is not treated as proof of a warm environment.

---

## Analytical Model

### Workflow Time

For functions F1 to F4 (Validate, Resize, Watermark, Store), with memory `m_i` and input image `x`:

```
T_workflow = sum_{i=1..4} D_i(m_i, x) + T_orchestration
```

- `D_i(m_i, x)` is the median observed duration of function `i` at memory `m_i` for image `x`.
- `T_orchestration` is the median residual between observed workflow time and the sum of Lambda handler durations. It was **555.93 ms** on the complete-case optimization dataset.
- This residual is an empirical estimate. It is not the duration of one specific Step Functions operation.

### Cost

```
C_i      = (M_i / 1024) * (B_i / 1000) * R_lambda + R_request
C_lambda = sum_{i=1..4} C_i
C_SF     = N_transitions * R_transition
C_total  = C_lambda + C_SF
```

- `M_i`: allocated memory (MB), `B_i`: billed duration (ms)
- `R_lambda`: Lambda GB-second rate, `R_request`: per-request charge
- `R_transition`: Step Functions state transition price

The model uses four configured transitions per workflow and configurable prices. It excludes S3 storage, CloudWatch Logs, data transfer, taxes and discounts.

### Memory Optimizer

The optimizer evaluates all 24 configurations and reports mean and median predicted duration, Lambda cost, Step Functions cost, total cost per execution and estimated monthly cost at a given volume. It identifies trade-offs through Pareto-frontier analysis.

---

## Results

### Data Integrity

| Measurement | Result |
|---|---:|
| Workflow executions | 154 |
| Successful workflows | 154 |
| Failed workflows | 0 |
| Lambda invocation records | 616 |
| Duplicate request IDs | 0 |
| Workflows without Lambda records | 0 |

### Dataset-Wide Baseline

Baseline configuration: Validate 256 MB, Resize 512 MB, Watermark 512 MB, Store 512 MB, across all 37 images.

| Metric | Result |
|---|---:|
| Mean predicted workflow duration | 1,198.15 ms |
| Median predicted workflow duration | 1,198.64 ms |
| Mean estimated cost per execution | $0.000106 |
| Estimated monthly cost at 10,000 executions | $1.056562 |

### Memory Configuration Optimization (3-image subset)

| Configuration | Validate | Resize | Watermark | Store | Mean predicted duration |
|---|---:|---:|---:|---:|---:|
| Fastest | 512 MB | 512 MB | 512 MB | 512 MB | 1,106.38 ms |
| Lowest cost | 256 MB | 384 MB | 384 MB | 384 MB | 1,273.98 ms |

The optimizer shows a trade-off between speed and cost. These are analytical predictions on a three-image matched subset, not results from 24 separate end-to-end AWS runs.

---

### Latest Application Estimate

All four functions at 512 MB, small sample image, observed cold-start mix:

| Metric | Result |
|---|---:|
| Predicted workflow duration | 1.27 s |
| Lambda handler time | 593 ms |
| Cost per execution | $0.00010576 |
| Monthly cost at 10,000 executions | $1.0576 |
| of which Lambda | $0.0576 |
| of which Step Functions | $1.0000 |

This differs from the 1,106.38 ms figure above, which is a mean over the three-image subset. Step Functions dominates the cost, so memory changes affect latency far more than total cost.

### Cold Starts

12 of the 154 workflows reported at least one Init Duration. The median total Init Duration across those workflows was 2,240.08 ms.

| Stage | Memory (MB) | Count | Median (ms) | Min (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|
| Validate | 256 | 2 | 532.0 | 527.4 | 536.7 |
| Validate | 384 | 2 | 534.2 | 507.1 | 561.3 |
| Validate | 512 | 3 | 511.8 | 377.1 | 517.3 |
| Resize | 384 | 1 | 601.1 | 601.1 | 601.1 |
| Resize | 512 | 6 | 627.6 | 600.6 | 1115.7 |
| Watermark | 384 | 2 | 648.8 | 644.3 | 653.3 |
| Watermark | 512 | 8 | 658.0 | 519.6 | 856.0 |
| Store | 384 | 2 | 497.3 | 477.4 | 517.2 |
| Store | 512 | 7 | 502.6 | 412.4 | 588.6 |

There are few observations per group, so treat these as indicative.

### Cost Validation

| Metric | Value |
|---|---:|
| Latest image predicted cost | $0.00010576 |
| Report-period model prediction | $0.00010402 |
| Actual AWS cost | Pending |
| Absolute percentage error | Pending |

Tagged data takes time to appear in Cost Explorer, so no prediction error is reported yet.

---

## Model Validation

**Method:** leave-one-execution-out holdout on the baseline configuration. For each held-out execution, function durations and orchestration overhead were estimated from the other eligible executions of the same image. Executions with a reported initialization duration were excluded. One image was excluded for lack of enough repeated executions.

### Workflow-Level Results (73 held-out predictions, 36 images)

| Metric | Result |
|---|---:|
| MAE | 66.06 ms |
| RMSE | 84.39 ms |
| MAPE | 5.52% |
| R-squared | 0.579 |
| Mean actual duration | 1,184.62 ms |
| Mean predicted duration | 1,174.23 ms |

### Function-Level Diagnostics

| Function | MAE | MAPE | R-squared |
|---|---:|---:|---:|
| Validate | 16.69 ms | 14.65% | -1.412 |
| Resize | 28.13 ms | 9.67% | 0.885 |
| Watermark | 20.10 ms | 13.13% | -0.267 |
| Store | 15.44 ms | 18.77% | -1.062 |

Resize is predicted best. The negative R-squared values for the other functions mean their individual predictions explain the observed variation poorly. The combined workflow estimate does better, because individual errors partly offset each other.

---

## Limitations

1. **Limited matched-image dataset:** only three images had direct measurements across every required memory configuration, so optimizer results are exploratory.
2. **Baseline-specific validation:** validation uses the baseline configuration and previously measured images. It does not show generalization to completely unseen images.
3. **Empirical orchestration estimate:** the overhead is a residual and may vary across executions.
4. **Initialization uncertainty:** a missing initialization duration does not conclusively prove a warm invocation.
5. **Sequential scope:** the model does not cover parallel branches, loops or complex orchestration structures.
6. **Cost scope:** the cost model includes Lambda and Step Functions only.
7. **Narrow memory range:** only 256 to 512 MB was tested, so the model does not show where the duration curve flattens at higher memory.

---

## Project Structure

```
serverless-workflow-research/
├── backend/
│   ├── api/                # API handler (Python) behind API Gateway
│   ├── lambdas/            # Validate, Resize, Watermark, Store functions
│   ├── shared/             # Shared backend code
│   ├── experiments/        # Experiment and measurement scripts
│   └── requirements.txt
├── deployment/             # Deployment files
├── docs/                   # Documentation
├── images/                 # README screenshots
├── frontend/               # Next.js application (deployed on Vercel)
│   ├── public/
│   └── src/
├── infrastructure/
│   ├── api_gateway/        # API Gateway configuration
│   ├── cors/               # CORS configuration
│   ├── dynamodb/           # DynamoDB table definitions
│   ├── eventbridge/        # EventBridge configuration
│   ├── iam/                # IAM roles and policies
│   └── scripts/            # Infrastructure helper scripts
├── research/
│   ├── datasets/           # Image dataset and manifest
│   └── experiments/        # Experiment run records
│       ├── workflow_1/
│       │   └── dataset_run_001.md
│       └── baseline_run_001.md
├── coldwatch-upload.json
└── README.md
```

---

## Security

- Each Lambda function should use its own IAM role with least-privilege permissions (policies are in `infrastructure/iam`).
- No AWS access keys are stored in source code or committed to the repository.
- Set an AWS Budgets alert and delete unused resources after testing.

- Experiments and cost collection run under an IAM user through the AWS CLI.
- Lambda and Step Functions use execution roles, and API Gateway is permitted to invoke the API Lambda.
- An inline policy gives the API Lambda read-only access to the memory settings of the four processing functions.

---

## Future Work

- **Complete cost validation** once Cost Explorer data is available.
- **Baseline comparison and leave-one-image-out validation** to test generalization.
- **Cold-start term:** add an expected cold-start cost using the recorded initialization durations.
- **Wider memory sweep** (for example 128 to 2048 MB) on more fully measured images.
- **Branch and parallel structures** using the paper's equations for probabilistic branches, loops and parallel paths.
- **Concurrent load testing** to measure throughput and scalability.

---

## Reference

Kumari A, Sahoo B, Behera RK. *Workflow aware analytical model to predict performance and cost of serverless execution.* Concurrency and Computation: Practice and Experience. 2023;e7743. doi:10.1002/cpe.7743
