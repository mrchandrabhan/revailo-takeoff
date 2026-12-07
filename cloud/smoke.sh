#!/usr/bin/env bash
set -euo pipefail

CLOUD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_MACHINE_ARN="$(terraform -chdir="$CLOUD_DIR" output -raw state_machine_arn)"
TABLE_NAME="$(terraform -chdir="$CLOUD_DIR" output -raw table_name)"
AWS_REGION="$(terraform -chdir="$CLOUD_DIR" output -raw aws_region)"

JOB_ID="takeoff-demo-$(date -u +%Y%m%dT%H%M%SZ)-${RANDOM}"
INPUT="$(printf '{"job_id":"%s","pages":[1,2,3]}' "$JOB_ID")"

wait_for_success() {
  local execution_arn="$1"
  local status=""
  for _ in $(seq 1 90); do
    status="$(aws stepfunctions describe-execution \
      --region "$AWS_REGION" \
      --execution-arn "$execution_arn" \
      --query status --output text)"
    if [[ "$status" == "SUCCEEDED" ]]; then
      printf 'execution_status=%s\n' "$status"
      return 0
    fi
    if [[ "$status" == "FAILED" || "$status" == "TIMED_OUT" || "$status" == "ABORTED" ]]; then
      aws stepfunctions describe-execution --region "$AWS_REGION" --execution-arn "$execution_arn"
      return 1
    fi
    sleep 1
  done
  echo "Timed out waiting for execution $execution_arn" >&2
  return 1
}

start_execution() {
  local execution_name="$1"
  local response
  response="$(aws stepfunctions start-execution \
    --region "$AWS_REGION" \
    --state-machine-arn "$STATE_MACHINE_ARN" \
    --name "$execution_name" \
    --input "$INPUT" \
    --output json)"
  local execution_arn
  execution_arn="$(python -c 'import json,sys; print(json.load(sys.stdin)["executionArn"])' <<< "$response")"
  printf 'execution_name=%s\nexecution_arn=%s\n' "$execution_name" "$execution_arn"
  wait_for_success "$execution_arn"
}

query_and_verify() {
  local label="$1"
  local response
  response="$(aws dynamodb query \
    --region "$AWS_REGION" \
    --table-name "$TABLE_NAME" \
    --key-condition-expression 'job_id = :job' \
    --expression-attribute-values "{\":job\":{\"S\":\"$JOB_ID\"}}" \
    --consistent-read \
    --output json)"
  printf '\n===== %s: DynamoDB Query (job_id=%s) =====\n' "$label" "$JOB_ID"
  printf '%s\n' "$response"
  python - "$label" "$response" <<'PY'
import json
import sys

label, raw = sys.argv[1], sys.argv[2]
items = json.loads(raw).get("Items", [])
actual = sorted(
    (int(item["page_no"]["N"]), int(item["area_sqft"]["N"]))
    for item in items
)
expected = [(1, 10), (2, 20), (3, 30)]
if actual != expected:
    raise SystemExit("{} expected {} but received {}".format(label, expected, actual))
print("verified_rows={}".format(actual))
PY
}

printf 'job_id=%s\n' "$JOB_ID"
start_execution "first-$(date -u +%Y%m%dT%H%M%S)-${RANDOM}"
query_and_verify "after_first_execution"

# Use a different Step Functions execution name and the exact same job_id.
start_execution "replay-$(date -u +%Y%m%dT%H%M%S)-${RANDOM}"
query_and_verify "after_replay"
