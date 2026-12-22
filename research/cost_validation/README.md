# ColdWatch actual AWS cost validation

This experiment compares ColdWatch's empirical Lambda + Step Functions cost model with AWS Cost Explorer's tagged `UnblendedCost` and usage quantities.

## Attribution scope

The `CostValidationScope=ImageWorkflow` tag is applied only to:

- `coldwatch-validate-image`
- `coldwatch-resize-image`
- `coldwatch-watermark-image`
- `coldwatch-store-image`
- `coldwatch-image-processing-workflow` (Standard Step Functions state machine)

The `coldwatch-api` Lambda is intentionally excluded because it handles dashboard/API traffic rather than the four-stage image workflow. S3 is also excluded from this validation because the current analytical model excludes S3 charges.

## 1. Create a feature branch

```bash
git switch main
git pull --ff-only origin main
git switch -c feat/aws-cost-validation
```

## 2. Apply resource tags

From the repository root in Git Bash:

```bash
bash research/cost_validation/tag_resources.sh
```

The script refuses to run unless the active AWS account is `884203718580`.

## 3. Activate the cost allocation tag

In AWS Billing and Cost Management, open **Cost allocation tags** and activate the user-defined key `CostValidationScope` (and `Project` if desired). Tagging resources alone is not sufficient: tag keys must be activated before they appear in Cost Explorer. New tag keys can take up to 24 hours to appear for activation, and the next billing-data refresh can take up to another 24 hours. Tag data is not retroactive; use a validation window after activation and refresh.

## 4. Run a controlled workload

After the tag is active, run a controlled set of image workflows through the existing state machine. Avoid running unrelated tests through these tagged functions/state machine during the same validation window. Record the start date and use an end date that is exclusive.

Cost Explorer is normally refreshed at least daily, and current-period data can lag. Wait until the Cost Explorer data for the validation window is available before collecting it.

## 5. Collect and compare costs

From the repository root, with the project's Python environment active and AWS credentials configured:

```bash
python research/cost_validation/collect_costs.py \
  --start YYYY-MM-DD \
  --end YYYY-MM-DD \
  --image-size medium \
  --cold-start-mode observed_mix \
  --validate-memory 512 \
  --resize-memory 512 \
  --watermark-memory 512 \
  --store-memory 512
```

The script counts Step Functions executions started in the requested range by default. It then estimates model cost for that number of one-image executions and queries Cost Explorer with the activated resource tag, grouped by service and usage type.

If you have an independently verified execution count and cannot retrieve Step Functions execution history, pass `--image-count N` to use that count instead.

Output files are written to `research/cost_validation/results/`:

- CSV: daily costs and usage quantities grouped by AWS service and usage type.
- JSON: execution counts, model-predicted cost, AWS Cost Explorer unblended cost, percentage errors, and limitations.

## Interpretation and research controls

- Treat Cost Explorer `UnblendedCost` as the AWS-reported cost metric for this window, not an exact per-execution invoice. AWS cost and usage data is delayed and can be revised.
- Keep usage quantities grouped by usage type. Lambda GB-seconds, Lambda requests, and Step Functions state transitions have different units and must not be summed together.
- Free-tier usage, credits, discounts, rounding, and account-wide consumption can cause the reported charge to differ from the model's on-demand estimate. Report these effects separately; do not describe a difference caused by free-tier coverage as analytical prediction error alone.
- The current model's Step Functions transition assumption must be checked against the deployed state-machine definition and observed usage-type quantity before interpreting its cost error. Step Functions charges each state transition, including retries; AWS's pricing example counts Start, task, and End transitions.
- The validation is strongest when the resources are tagged, the test window is isolated, and the exact executions in that window are counted.
- Cost Explorer's `GetCostAndUsage` API is chargeable per request. Avoid polling it repeatedly; run it after the billing data refresh.

## Permissions

The CLI principal needs `sts:GetCallerIdentity`, `lambda:TagResource`, and `states:TagResource` for setup. The collector needs `ce:GetCostAndUsage` and `states:ListExecutions`. It uses the default AWS credential chain and Cost Explorer in `us-east-1`.
