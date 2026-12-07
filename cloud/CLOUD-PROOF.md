# Cloud proof and execution record

**Status: BLOCKED — no AWS deployment or execution was possible from this environment.** This file records the real preflight results. It does not claim a Terraform validation, AWS deployment, Step Functions execution, DynamoDB query, or resource teardown that did not happen.

- **Intended AWS Region:** `us-east-2` (the Terraform default; AWS access is not connected to this execution environment).
- **Preflight timestamp (UTC):** `2026-12-07T00:23:42Z`.
- **Authenticated AWS account:** not available; account identity could not be queried.
- **User-provided update:** the user reports that an AWS account has now been created, but no AWS credential/profile connection was supplied to this execution environment. No access keys were requested or stored here.

## Tool and credential preflight

Commands were run from the repository root on 2026-12-07.

```text
$ command -v terraform
# no output; exit 1

$ terraform -chdir=cloud fmt -check -recursive
bash: terraform: command not found
terraform_fmt_exit=127

$ terraform -chdir=cloud validate
bash: terraform: command not found
terraform_validate_exit=127

$ command -v aws
# no output; exit 1

$ aws sts get-caller-identity --region us-east-2
bash: aws: command not found
aws_identity_exit=127

$ env | grep -E '^(AWS_|TF_VAR_)'
# no matching variables; exit 1
```

An attempt to obtain an HCL parser from the configured Python package index also failed because this runtime cannot resolve the package host (`Temporary failure in name resolution`). The HCL files have therefore **not** been parsed by Terraform or an independent HCL parser. The smoke script's shell syntax was checked locally:

```text
$ bash -n cloud/smoke.sh
bash -n cloud/smoke.sh: PASS
```

## Required AWS evidence — not captured

| Required item | Status | Actual result / reason |
| --- | --- | --- |
| `terraform -chdir=cloud fmt -check -recursive` | BLOCKED | Terraform executable missing; exit 127 |
| `terraform -chdir=cloud validate` | BLOCKED | Terraform executable missing; exit 127 |
| `terraform -chdir=cloud apply` | NOT RUN | No Terraform executable or authenticated AWS identity |
| Step Functions Standard execution reaches `SUCCEEDED` | NOT RUN | No state machine deployed |
| First DynamoDB query returns pages 1/2/3 with areas 10/20/30 | NOT RUN | No table deployed |
| Replay under a new execution name preserves exactly those rows | NOT RUN | No table deployed |
| `terraform -chdir=cloud destroy` | NOT RUN | No resources were created |
| Final AWS resource-absence checks | NOT RUN | No resources were created |

No AWS resources were created by this attempt, so there is nothing to tear down from this environment.

## What was tested locally

The worker has eleven offline test cases, using a fake DynamoDB table. They verify first-write behavior, idempotent replay, rejection of conflicting existing data, and validation of malformed events before any DynamoDB access:

```text
$ python -m pytest -q cloud/tests/test_worker.py
...........                                                              [100%]
11 passed
```

The smoke script passed `bash -n`. DynamoDB verification queries now use `--consistent-read` so an immediate post-execution check does not depend on eventual read consistency. The smoke script has not been run against AWS. The offline tests do **not** validate AWS IAM, DynamoDB condition-expression behavior, Step Functions integration, Terraform syntax/provider schemas, or deployed resource state.

Part 1 was verified separately from `takeoff-pipeline/`:

```text
$ python -m pytest -q
....................................                                     [100%]
36 passed

$ python -m compileall -q takeoff scripts tests
# exit 0
```

The original candidate baseline was `28 passed`. With the new regression tests copied into the untouched baseline, all six regression tests fail; with the fixes, the full local suite is `36 passed`. These are local-only test results, not cloud execution evidence.

## Deployment and replay commands (for an AWS-enabled environment)

After installing Terraform, configuring AWS credentials with appropriate least-privilege permissions, and confirming `aws sts get-caller-identity --region us-east-2`, run:

```bash
terraform -chdir=cloud init
terraform -chdir=cloud fmt -check -recursive
terraform -chdir=cloud validate
terraform -chdir=cloud apply
./cloud/smoke.sh
```

The smoke script starts a first Standard execution, waits for `SUCCEEDED`, queries DynamoDB by `job_id`, starts a second execution with a different execution name but the same `job_id`, and queries the same key partition again. It asserts exactly `(1,10)`, `(2,20)`, `(3,30)` after both executions. Save the **actual command output** here after a real deployment; do not replace it with expected output.

## Teardown and final absence checks

After capturing real successful execution and replay evidence, run and record:

```bash
terraform -chdir=cloud destroy
```

Then confirm the stack is absent in `us-east-2` (IAM roles are account-global):

```bash
aws stepfunctions list-state-machines --region us-east-2 \
  --query "stateMachines[?name=='revailo-takeoff-demo-workflow'].stateMachineArn" --output text
aws lambda list-functions --region us-east-2 \
  --query "Functions[?FunctionName=='revailo-takeoff-demo-worker'].FunctionName" --output text
aws dynamodb list-tables --region us-east-2 \
  --query "TableNames[?@=='revailo-takeoff-demo-results']" --output text
aws logs describe-log-groups --region us-east-2 \
  --log-group-name-prefix '/aws/lambda/revailo-takeoff-demo-worker' \
  --query "logGroups[?logGroupName=='/aws/lambda/revailo-takeoff-demo-worker'].logGroupName" --output text
aws iam get-role --role-name revailo-takeoff-demo-lambda-role
aws iam get-role --role-name revailo-takeoff-demo-sfn-role
```

The four list queries should return no matching resource. Each IAM `get-role` call should return `NoSuchEntity`. These are **expected checks, not observed results**; update this file only with the actual output from a real teardown.

## What remains unverified and next cloud failure test

The Terraform configuration was not run through `fmt`, `validate`, `plan`, or `apply`. The ASL definition, AWS provider schema, IAM policies and runtime integration therefore remain unverified against AWS. The next cloud failure test should force a Lambda timeout immediately after the conditional DynamoDB write succeeds. Step Functions may retry the task; the repeated invocation must read and validate the existing `(job_id, page_no)` result, return successfully, and leave the stored value unchanged.
