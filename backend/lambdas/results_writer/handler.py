
import json
import os
import boto3
from boto3.dynamodb.conditions import Key
from datetime import datetime, timezone
from decimal import Decimal

dynamodb = boto3.resource("dynamodb")
TABLE = dynamodb.Table(os.environ["TABLE_NAME"])


def handler(event, context):
    print("Received Step Functions event:", json.dumps(event, default=str))

    detail = event.get("detail", {})
    execution_arn = detail.get("executionArn")
    status = detail.get("status")

    if not execution_arn or not status:
        raise ValueError("Event is missing executionArn or status")

    result = TABLE.query(
        IndexName="execution-arn-index",
      KeyConditionExpression=Key("execution_arn").eq(execution_arn),
    )

    items = result.get("Items", [])

    # Raising an error lets EventBridge retry if the API's DynamoDB
    # update has not completed when the workflow event arrives.
    if not items:
        raise RuntimeError(
            f"No job found yet for execution {execution_arn}"
        )

    job = items[0]
    job_id = job["job_id"]

    update_values = {
        ":status": status,
        ":completed": datetime.now(timezone.utc).isoformat(),
    }

    update_expression = "SET #s = :status, completed_at = :completed"
    expression_names = {"#s": "status"}

    if status == "SUCCEEDED":
        output_raw = detail.get("output", "{}")

        try:
            output = json.loads(output_raw) if isinstance(output_raw, str) else output_raw
        except json.JSONDecodeError:
            output = {}

        update_values[":output"] = output
        update_expression += ", workflow_output = :output"

        if output.get("key"):
            update_values[":output_key"] = output["key"]
            update_expression += ", output_key = :output_key"

    else:
        update_values[":error"] = detail.get("error", "Workflow failed")
        update_values[":cause"] = detail.get("cause", "Unknown cause")
        update_expression += ", error = :error, cause = :cause"

    TABLE.update_item(
        Key={"job_id": job_id},
        UpdateExpression=update_expression,
        ExpressionAttributeNames=expression_names,
        ExpressionAttributeValues=update_values,
    )

    return {
        "job_id": job_id,
        "execution_arn": execution_arn,
        "status": status,
    }
