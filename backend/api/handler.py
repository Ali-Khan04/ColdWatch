
import json
import os
import uuid
import boto3
from datetime import datetime, timezone
from urllib.parse import unquote
from estimator import estimate_workload
from optimizer import optimize_under_budget

try:
    from estimator import estimate_workload
except ImportError:
    # Allows importing through backend.api during local testing.
    from .estimator import estimate_workload

s3 = boto3.client("s3")
sfn = boto3.client("stepfunctions")
dynamodb = boto3.resource("dynamodb")

TABLE = dynamodb.Table(os.environ["TABLE_NAME"])
BUCKET = os.environ["BUCKET_NAME"]
STATE_MACHINE_ARN = os.environ["STATE_MACHINE_ARN"]

ALLOWED_TYPES = {
    "image/jpeg",
    "image/png",
}

PIPELINE_STAGES = [
    {
        "state_name": "ValidateImage",
        "label": "Validate image",
        "function_name": "coldwatch-validate-image",
    },
    {
        "state_name": "ResizeImage",
        "label": "Resize image",
        "function_name": "coldwatch-resize-image",
    },
    {
        "state_name": "WatermarkImage",
        "label": "Watermark image",
        "function_name": "coldwatch-watermark-image",
    },
    {
        "state_name": "StoreImage",
        "label": "Store image",
        "function_name": "coldwatch-store-image",
    },
]


def response(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": os.environ.get("CORS_ORIGIN", "*"),
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": json.dumps(body, default=str),
    }


def body_json(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        raw = base64.b64decode(raw).decode("utf-8")
    return json.loads(raw)


def handler(event, context):
    try:
        method = event.get("requestContext", {}).get("http", {}).get("method")
        path = event.get("rawPath", "")

         # AWS Cost Explorer validation report
        if method == "GET" and path.rstrip("/") == "/cost-validation":
            try:
                report_key = "research/cost_validation/latest.json"

                obj = s3.get_object(
                    Bucket=BUCKET,
                    Key=report_key
                )

                report = json.loads(
                    obj["Body"].read().decode("utf-8")
                )

                usage_rows = report.get(
                    "usage_by_service_and_usage_type", []
                )

                billing_available = len(usage_rows) > 0

                return response(200, {
                    "status": (
                        "available" if billing_available else "pending"
                    ),
                    "report_available": True,
                    "billing_data_available": billing_available,
                    "message": (
                        "AWS billing data is available."
                        if billing_available
                        else (
                            "The report exists, but AWS Cost Explorer "
                            "has not returned tagged billing data yet."
                        )
                    ),
                    "report": report
                })

            except s3.exceptions.NoSuchKey:
                return response(200, {
                    "status": "pending",
                    "report_available": False,
                    "billing_data_available": False,
                    "message": "No cost validation report has been uploaded yet."
                })

            except Exception as exc:
                error_code = (
                    exc.response.get("Error", {}).get("Code", "")
                    if hasattr(exc, "response") else ""
                )

                if error_code in ("NoSuchKey", "404", "NotFound"):
                    return response(200, {
                        "status": "pending",
                        "report_available": False,
                        "billing_data_available": False,
                        "message": "No cost validation report has been uploaded yet."
                    })

                print("Cost validation error:", repr(exc))
                return response(500, {
                    "error": "Unable to retrieve cost validation report"
                })

        # Performance and cost estimator
        if method == "POST" and path == "/estimate":
            result = estimate_workload(body_json(event))
            return response(200, result)
        # Budget-constrained memory optimizer
        if method == "POST" and path.rstrip("/") == "/optimize":
            try:
                result = optimize_under_budget(body_json(event))
                return response(200, result)

            except ValueError as exc:
                return response(400, {"error": str(exc)})

            except Exception:
                import traceback
                print("Optimizer error:", traceback.format_exc())
                return response(
                    500,
                    {"error": "Unable to optimize configuration"}
                )
        if method == "OPTIONS":
            return response(200, {"message": "OK"})

        if method == "POST" and path == "/uploads/presign":
            return create_upload(event)

        if method == "POST" and path == "/jobs":
            return start_job(event)

        if method == "GET" and path == "/jobs":
            return list_jobs()

        if method == "GET" and path.startswith("/jobs/"):
            job_id = unquote(path.rsplit("/", 1)[-1])
            return get_job(job_id)

        return response(404, {"error": "Route not found"})

    except ValueError as exc:
        return response(400, {"error": str(exc)})
    except Exception:
        print("Unhandled API error", __import__("traceback").format_exc())
        return response(500, {"error": "Internal server error"})


def create_upload(event):
    data = body_json(event)
    filename = os.path.basename(data.get("filename", ""))
    content_type = data.get("content_type", "")

    if not filename:
        raise ValueError("filename is required")

    if content_type not in ALLOWED_TYPES:
        raise ValueError("Only JPEG and PNG images are supported")

    extension = ".png" if content_type == "image/png" else ".jpg"
    job_id = str(uuid.uuid4())
    key = f"coldwatch-input/{job_id}/{filename}"

    upload_url = s3.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": BUCKET,
            "Key": key,
            "ContentType": content_type,
        },
        ExpiresIn=600,
    )

    now = datetime.now(timezone.utc).isoformat()

    TABLE.put_item(Item={
        "job_id": job_id,
        "status": "UPLOAD_PENDING",
        "bucket": BUCKET,
        "input_key": key,
        "filename": filename,
        "content_type": content_type,
        "created_at": now,
    })

    return response(200, {
        "job_id": job_id,
        "upload_url": upload_url,
        "bucket": BUCKET,
        "key": key,
        "expires_in": 600,
    })


def start_job(event):
    data = body_json(event)
    job_id = data.get("job_id")

    if not job_id:
        raise ValueError("job_id is required")

    result = TABLE.get_item(Key={"job_id": job_id})
    item = result.get("Item")

    if not item:
        return response(404, {"error": "Job not found"})

    if item.get("status") != "UPLOAD_PENDING":
        return response(409, {"error": "Job has already been submitted"})

    # Confirm the uploaded object exists before starting the workflow.
    s3.head_object(Bucket=item["bucket"], Key=item["input_key"])

    execution_name = f"cw-{job_id.replace('-', '')}"

    execution = sfn.start_execution(
        stateMachineArn=STATE_MACHINE_ARN,
        name=execution_name,
        input=json.dumps({
            "bucket": item["bucket"],
            "key": item["input_key"],
        }),
    )

    TABLE.update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET #s = :status, execution_arn = :arn, "
            "started_at = :started"
        ),
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":status": "RUNNING",
            ":arn": execution["executionArn"],
            ":started": datetime.now(timezone.utc).isoformat(),
        },
    )

    return response(202, {
        "job_id": job_id,
        "status": "RUNNING",
        "execution_arn": execution["executionArn"],
    })


def list_jobs():
    result = TABLE.scan(Limit=50)
    jobs = result.get("Items", [])
    jobs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return response(200, {"jobs": jobs})


def get_job(job_id):
    result = TABLE.get_item(Key={"job_id": job_id})
    item = result.get("Item")

    if not item:
        return response(404, {"error": "Job not found"})

    return response(200, item)

import json
import os
import uuid
import boto3
from datetime import datetime, timezone
from urllib.parse import unquote

s3 = boto3.client("s3")
sfn = boto3.client("stepfunctions")
dynamodb = boto3.resource("dynamodb")

TABLE = dynamodb.Table(os.environ["TABLE_NAME"])
BUCKET = os.environ["BUCKET_NAME"]
STATE_MACHINE_ARN = os.environ["STATE_MACHINE_ARN"]

ALLOWED_TYPES = {
    "image/jpeg",
    "image/png",
}
MAX_UPLOAD_BYTES = 3_670_016 
def response(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": os.environ.get("CORS_ORIGIN", "*"),
            "Access-Control-Allow-Headers": "Content-Type",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
        },
        "body": json.dumps(body, default=str),
    }


def body_json(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64
        raw = base64.b64decode(raw).decode("utf-8")
    return json.loads(raw)


def handler(event, context):
    try:
        method = event.get("requestContext", {}).get("http", {}).get("method")
        path = event.get("rawPath", "")

        if method == "OPTIONS":
            return response(200, {"message": "OK"})

        if method == "POST" and path == "/uploads/presign":
            return create_upload(event)

        if method == "POST" and path == "/jobs":
            return start_job(event)

        if method == "GET" and path == "/jobs":
            return list_jobs()

        if method == "GET" and path.startswith("/jobs/"):
            job_id = unquote(path.rsplit("/", 1)[-1])
            return get_job(job_id)

        return response(404, {"error": "Route not found"})

    except ValueError as exc:
        return response(400, {"error": str(exc)})
    except Exception:
        print("Unhandled API error", __import__("traceback").format_exc())
        return response(500, {"error": "Internal server error"})


def create_upload(event):
    data = body_json(event)

    filename = os.path.basename(data.get("filename", ""))
    content_type = data.get("content_type", "")

    # Validate file size
    try:
        content_length = int(data.get("content_length", 0))
    except (TypeError, ValueError):
        raise ValueError("Invalid image size")

    if content_length < 1 or content_length > MAX_UPLOAD_BYTES:
        raise ValueError("Image must be between 1 byte and 3.5 MB")

    # Validate filename
    if not filename:
        raise ValueError("filename is required")

    # Validate file type
    if content_type not in ALLOWED_TYPES:
        raise ValueError("Only JPEG and PNG images are supported")

    job_id = str(uuid.uuid4())
    key = f"coldwatch-input/{job_id}/{filename}"

    # Generate size-bound presigned URL
    upload_url = s3.generate_presigned_url(
    "put_object",
    Params={
        "Bucket": BUCKET,
        "Key": key,
        "ContentType": content_type,
        "ContentLength": content_length,
    },
    ExpiresIn=600,
)

    now = datetime.now(timezone.utc).isoformat()

    TABLE.put_item(Item={
        "job_id": job_id,
        "status": "UPLOAD_PENDING",
        "bucket": BUCKET,
        "input_key": key,
        "filename": filename,
        "content_type": content_type,
        "content_length": content_length,
        "created_at": now,
    })

    return response(200, {
        "job_id": job_id,
        "upload_url": upload_url,
        "bucket": BUCKET,
        "key": key,
        "expires_in": 600,
    })


def start_job(event):
    data = body_json(event)
    job_id = data.get("job_id")

    if not job_id:
        raise ValueError("job_id is required")

    result = TABLE.get_item(Key={"job_id": job_id})
    item = result.get("Item")

    if not item:
        return response(404, {"error": "Job not found"})

    if item.get("status") != "UPLOAD_PENDING":
        return response(409, {"error": "Job has already been submitted"})

    # Confirm the uploaded object exists before starting the workflow.
    s3.head_object(Bucket=item["bucket"], Key=item["input_key"])

    execution_name = f"cw-{job_id.replace('-', '')}"

    execution = sfn.start_execution(
        stateMachineArn=STATE_MACHINE_ARN,
        name=execution_name,
        input=json.dumps({
            "bucket": item["bucket"],
            "key": item["input_key"],
        }),
    )

    TABLE.update_item(
        Key={"job_id": job_id},
        UpdateExpression=(
            "SET #s = :status, execution_arn = :arn, "
            "started_at = :started"
        ),
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":status": "RUNNING",
            ":arn": execution["executionArn"],
            ":started": datetime.now(timezone.utc).isoformat(),
        },
    )

    return response(202, {
        "job_id": job_id,
        "status": "RUNNING",
        "execution_arn": execution["executionArn"],
    })


def list_jobs():
    result = TABLE.scan(Limit=50)
    jobs = result.get("Items", [])

    jobs.sort(
        key=lambda x: x.get("created_at", ""),
        reverse=True,
    )

    for job in jobs:
        execution_arn = job.get("execution_arn")

        if not execution_arn:
            continue

        try:
            execution = sfn.describe_execution(
                executionArn=execution_arn
            )

            actual_status = execution["status"]

            # Repair stale DynamoDB statuses.
            if job.get("status") != actual_status:
                TABLE.update_item(
                    Key={"job_id": job["job_id"]},
                    UpdateExpression="SET #s = :status",
                    ExpressionAttributeNames={
                        "#s": "status"
                    },
                    ExpressionAttributeValues={
                        ":status": actual_status
                    },
                )

            job["status"] = actual_status

        except Exception as exc:
            print(
                f"Unable to reconcile job {job['job_id']}: {exc}"
            )

    return response(200, {"jobs": jobs})


def get_execution_progress(execution_arn, bucket):
    description = sfn.describe_execution(
        executionArn=execution_arn
    )

    # Read the complete chronological execution history.
    events = []
    request = {
        "executionArn": execution_arn,
        "maxResults": 100,
        "reverseOrder": False,
        "includeExecutionData": False,
    }

    while True:
        result = sfn.get_execution_history(**request)
        events.extend(result.get("events", []))

        next_token = result.get("nextToken")
        if not next_token:
            break

        request["nextToken"] = next_token

    pipeline = []

    for stage in PIPELINE_STAGES:
        pipeline.append({
            **stage,
            "status": "PENDING",
            "started_at": None,
            "finished_at": None,
            "duration_ms": None,
            "error": None,
        })

    stages_by_name = {
        stage["state_name"]: stage
        for stage in pipeline
    }

    active_stage = None

    for event in events:
        event_type = event.get("type")
        timestamp = event.get("timestamp")

        timestamp_text = (
            timestamp.isoformat()
            if timestamp else None
        )

        if event_type == "TaskStateEntered":
            details = event.get("stateEnteredEventDetails", {})
            name = details.get("name")

            stage = stages_by_name.get(name)

            if stage:
                active_stage = name
                stage["status"] = "RUNNING"
                stage["started_at"] = timestamp_text

        elif event_type == "TaskStateExited":
            details = event.get("stateExitedEventDetails", {})
            name = details.get("name")

            stage = stages_by_name.get(name)

            if stage:
                stage["status"] = "SUCCEEDED"
                stage["finished_at"] = timestamp_text

                started = stage.get("started_at")

                if started and timestamp:
                    started_at = datetime.fromisoformat(started)

                    stage["duration_ms"] = round(
                        (timestamp - started_at).total_seconds() * 1000,
                        2,
                    )

            if active_stage == name:
                active_stage = None

        elif event_type in {
            "TaskFailed",
            "TaskTimedOut",
            "TaskStateAborted",
            "TaskStartFailed",
            "TaskSubmitFailed",
            "LambdaFunctionFailed",
            "LambdaFunctionTimedOut",
            "LambdaFunctionStartFailed",
        }:
            stage = stages_by_name.get(active_stage)

            if stage:
                detail_key = {
                    "TaskFailed": "taskFailedEventDetails",
                    "TaskTimedOut": "taskTimedOutEventDetails",
                    "TaskStateAborted": "taskStateAbortedEventDetails",
                    "TaskStartFailed": "taskStartFailedEventDetails",
                    "TaskSubmitFailed": "taskSubmitFailedEventDetails",
                    "LambdaFunctionFailed": "lambdaFunctionFailedEventDetails",
                    "LambdaFunctionTimedOut": "lambdaFunctionTimedOutEventDetails",
                    "LambdaFunctionStartFailed": "lambdaFunctionStartFailedEventDetails",
                }.get(event_type)

                details = event.get(detail_key, {}) if detail_key else {}

                stage["status"] = "FAILED"
                stage["finished_at"] = timestamp_text
                stage["error"] = details.get(
                    "error",
                    "Lambda task failed",
                )

                stage["cause"] = details.get("cause", "")

    execution_status = description.get("status")

    if execution_status in {"FAILED", "TIMED_OUT", "ABORTED"}:
        stage = stages_by_name.get(active_stage)

        if stage and stage["status"] == "RUNNING":
            stage["status"] = "FAILED"

            stage["error"] = description.get(
                "error",
                "Workflow execution failed",
            )

            stage["cause"] = description.get("cause", "")

    # Decode the final Step Functions output.
    workflow_output = None
    output_key = None
    result_url = None

    raw_output = description.get("output")

    if raw_output:
        try:
            workflow_output = json.loads(raw_output)

            if isinstance(workflow_output, dict):
                output_key = workflow_output.get("key")

        except json.JSONDecodeError:
            workflow_output = None

    # Generate a temporary URL for the processed image.
    if output_key and execution_status == "SUCCEEDED":
        try:
            result_url = s3.generate_presigned_url(
                "get_object",
                Params={
                    "Bucket": bucket,
                    "Key": output_key,
                },
                ExpiresIn=900,
            )
        except Exception:
            print("Could not generate processed-image URL")

    return {
        "progress_available": True,
        "execution_status": execution_status,
        "execution_started_at": description.get("startDate"),
        "execution_stopped_at": description.get("stopDate"),
        "pipeline": pipeline,
        "workflow_output": workflow_output,
        "output_key": output_key,
        "result_url": result_url,
        "execution_error": description.get("error"),
        "execution_cause": description.get("cause"),
    }


def get_job(job_id):
    result = TABLE.get_item(
        Key={"job_id": job_id}
    )

    item = result.get("Item")

    if not item:
        return response(404, {"error": "Job not found"})

    execution_arn = item.get("execution_arn")

    if execution_arn:
        try:
            progress = get_execution_progress(
                execution_arn,
                item["bucket"],
            )

            item.update(progress)

            if progress.get("execution_status"):
                item["status"] = progress["execution_status"]

        except Exception as exc:
            print("Could not retrieve execution progress:", str(exc))

            item["progress_available"] = False
            item["progress_error"] = (
                "Execution history is temporarily unavailable."
            )

    return response(200, item)

_existing_handler = handler


def handler(event, context):
    method = (
        event.get("requestContext", {})
        .get("http", {})
        .get("method")
    )

    path = event.get("rawPath", "").rstrip("/")

    # Performance and cost estimator
    if method == "POST" and path == "/estimate":
        try:
            result = estimate_workload(body_json(event))
            return response(200, result)

        except ValueError as exc:
            return response(400, {"error": str(exc)})

        except Exception:
            import traceback
            print("Estimator error:", traceback.format_exc())
            return response(
                500,
                {"error": "Unable to calculate estimate"}
            )

    # Budget-constrained optimizer
    if method == "POST" and path == "/optimize":
        try:
            result = optimize_under_budget(body_json(event))
            return response(200, result)

        except ValueError as exc:
            return response(400, {"error": str(exc)})

        except Exception:
            import traceback
            print("Optimizer error:", traceback.format_exc())
            return response(
                500,
                {"error": "Unable to optimize configuration"}
            )

    # Actual AWS cost validation report (read-only S3-backed summary).
    if method == "GET" and path == "/cost-validation":
        try:
            return get_cost_validation()
        except Exception:
            import traceback
            print("Cost validation endpoint error:", traceback.format_exc())
            return response(500, {"error": "Unable to retrieve cost validation report"})

    # Preserve all existing upload and job routes.
    return _existing_handler(event, context)

# The collector uploads its latest JSON report to this key. The browser never
# receives AWS credentials and never calls Cost Explorer directly.
COST_VALIDATION_S3_KEY = os.environ.get(
    "COST_VALIDATION_S3_KEY",
    "research/cost_validation/latest.json",
)


def get_cost_validation():
    """Return a compact dashboard summary from the latest collector report."""
    try:
        obj = s3.get_object(Bucket=BUCKET, Key=COST_VALIDATION_S3_KEY)
    except Exception as exc:
        error = getattr(exc, "response", {}).get("Error", {})
        code = str(error.get("Code", ""))
        if code in {"NoSuchKey", "404", "NotFound"}:
            return response(200, {
                "status": "pending",
                "message": (
                    "No cost-validation report has been published to S3 yet. "
                    "Run the collector and upload its JSON report."
                ),
                "updated_at": None,
                "period": None,
                "workload": None,
                "predicted_model_cost_usd": None,
                "aws_cost_explorer_unblended_cost_usd": None,
                "absolute_percentage_error_vs_model_percent": None,
                "usage_by_service_and_usage_type": [],
            })
        raise

    report = json.loads(obj["Body"].read().decode("utf-8"))
    usage_rows = report.get("usage_by_service_and_usage_type") or []
    has_cost_explorer_rows = len(usage_rows) > 0
    updated_at = obj.get("LastModified")
    if updated_at is not None:
        updated_at = updated_at.isoformat()

    return response(200, {
        "status": "available" if has_cost_explorer_rows else "pending",
        "message": (
            "Tagged Cost Explorer usage rows are available for this period."
            if has_cost_explorer_rows
            else "The report exists, but Cost Explorer has not returned tagged cost rows yet. Activate the cost allocation tag and allow billing data to propagate."
        ),
        "updated_at": updated_at,
        "report_key": COST_VALIDATION_S3_KEY,
        "period": report.get("period"),
        "attribution": report.get("attribution"),
        "workload": report.get("workload"),
        "predicted_model_cost_usd": report.get("predicted_model_cost_usd"),
        "aws_cost_explorer_unblended_cost_usd": (
            report.get("aws_cost_explorer_unblended_cost_usd")
            if has_cost_explorer_rows else None
        ),
        "absolute_percentage_error_vs_model_percent": (
            report.get("absolute_percentage_error_vs_model_percent")
            if has_cost_explorer_rows else None
        ),
        "usage_by_service_and_usage_type": usage_rows,
        "limitations": report.get("limitations", []),
    })
