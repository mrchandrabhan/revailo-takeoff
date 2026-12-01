"""Idempotent page worker for the Terraform Step Functions demo."""

import os

import boto3
from botocore.exceptions import ClientError


def lambda_handler(event, context):
    job_id = str(event["job_id"])
    page_no = int(event["page_no"])
    if not job_id.strip():
        raise ValueError("job_id must not be empty")
    if page_no < 1:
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
