"""Idempotent page worker for the Terraform Step Functions demo."""

import os

import boto3
from botocore.exceptions import ClientError


def lambda_handler(event, context):
    if not isinstance(event, dict):
        raise ValueError("event must be a JSON object")

    job_id = event.get("job_id")
    page_no = event.get("page_no")
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError("job_id must be a non-empty string")
    job_id = job_id.strip()
    if isinstance(page_no, bool) or not isinstance(page_no, int) or page_no < 1:
        raise ValueError("page_no must be a positive integer")

    area_sqft = page_no * 10
    table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    key = {"job_id": job_id, "page_no": page_no}

    try:
        table.put_item(
            Item={**key, "area_sqft": area_sqft},
            ConditionExpression="attribute_not_exists(job_id) AND attribute_not_exists(page_no)",
        )
        status = "created"
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise

        # A replay must preserve the first value. Verify it rather than
        # silently accepting a conflicting record.
        existing = table.get_item(Key=key, ConsistentRead=True).get("Item")
        if existing is None or int(existing["area_sqft"]) != area_sqft:
            raise RuntimeError("existing page result conflicts with deterministic measurement") from exc
        status = "already_present"

    return {**key, "area_sqft": area_sqft, "status": status}
