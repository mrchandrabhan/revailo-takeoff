# Cloud proof and execution record

**Status: BLOCKED — no AWS deployment or execution was possible from this environment.** This record intentionally documents the blocker instead of fabricating Terraform or AWS output.

- **Target region:** `us-east-2` (the default in `variables.tf`, and the region named in the supplied local app configuration; not verified against an AWS account).
- **Check timestamp:** `2026-12-01T19:02:03Z`.
- **AWS account:** not verified; no account ID is recorded.

## Tool and identity checks

Commands were run from the repository root:

```text
$ terraform -chdir=cloud fmt -check -recursive
bash: terraform: command not found
terraform_exit=127

$ aws sts get-caller-identity --region us-east-2
bash: aws: command not found
aws_exit=127

credential/config variable names present:
```

No `AWS_*` or `TF_*` environment variable names were present. There is no Terraform/OpenTofu executable and no AWS CLI in this execution environment. Since identity could not be queried, AWS access and permissions could not be established.

## Required cloud evidence — not captured

| Required item | Status | Reason |
| --- | --- | --- |
| `terraform -chdir=cloud fmt -check -recursive` | BLOCKED, exit 127 | Terraform executable missing |
| `terraform -chdir=cloud validate` | NOT RUN | Terraform executable missing |
| `terraform -chdir=cloud apply` | NOT RUN | Terraform executable and verified AWS access missing |
| Step Functions execution reaches `SUCCEEDED` | NOT RUN | No state machine deployed |
| First query returns exactly pages 1/2/3 with areas 10/20/30 | NOT RUN | No DynamoDB table deployed |
| Replay under a new execution name preserves exactly those rows | NOT RUN | No DynamoDB table deployed |
| `terraform -chdir=cloud destroy` | NOT RUN | No resources were created |
| Final AWS resource-absence checks | NOT RUN | No resources were created |

No AWS resources were created by this attempt, so there is nothing to tear down from this environment.

## What was tested locally

The Lambda handler's deterministic key/value and replay behavior has two offline tests:

```text
$ python -m pytest -q cloud/tests/test_worker.py
..                                                                       [100%]
2 passed
```

These tests use a fake DynamoDB table to verify first-write behavior, idempotent replay and conflict detection. They do **not** validate AWS IAM, DynamoDB condition-expression behavior, Step Functions integration, Terraform syntax/provider schemas, or deployed resource state.

The Terraform and smoke-run artifacts are in this directory. After installing Terraform and configuring AWS credentials with least-privilege permissions, run:

```bash
terraform -chdir=cloud init
terraform -chdir=cloud fmt -check -recursive
terraform -chdir=cloud validate
terraform -chdir=cloud apply
./cloud/smoke.sh
```

The smoke script starts a first Standard execution, queries DynamoDB by `job_id`, starts a second execution with a different execution name but the same `job_id`, then queries the same partition key again. It asserts exactly `(1,10)`, `(2,20)`, `(3,30)` both times. Save the actual command output here before destroying the resources.

## Teardown and final absence checks

After capturing a real successful run, record the Terraform destroy output:

```bash
terraform -chdir=cloud destroy
```

Then confirm that the exact stack resources are absent in `us-east-2` (the two IAM roles are global IAM resources):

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

The four list queries should return no matching resource. Each IAM `get-role` call should return `NoSuchEntity`. These are **instructions for a future verified run**, not results observed in this environment. The proof file must be updated with real output after deployment and destroy.

## What remains unverified and next cloud failure test

The Terraform configuration was not run through `fmt`, `validate`, `plan`, or `apply`, and the ASL definition, provider schema, IAM policies and runtime integration therefore remain unverified against AWS. I would next test a Lambda timeout immediately after its conditional DynamoDB write succeeds: Step Functions may retry the task, and the repeated invocation must read and validate the existing `(job_id, page_no)` result, return successfully, and leave the stored value unchanged.
