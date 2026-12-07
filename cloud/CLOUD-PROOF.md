# Cloud proof and execution record

**Status: COMPLETE — AWS deployment, first execution, idempotent replay, Terraform teardown, and independent resource-absence checks all succeeded.**

This evidence was collected from the user's Windows 11 workstation in Git Bash on 2026-12-07. The AWS account number is intentionally redacted in this document.

- **AWS Region:** `us-east-2`
- **Terraform:** `v1.17.2` (`windows_amd64`)
- **AWS CLI:** `aws-cli/2.43.3` (`Windows/11`)
- **AWS identity:** `aws sts get-caller-identity --region us-east-2` succeeded. The authenticated IAM user was `revalio`; account ID omitted.
- **Terraform providers installed by init:** `hashicorp/archive v2.8.1` and `hashicorp/aws v6.75.0`.

## Terraform initialization and validation

Commands were run from the repository root:

```text
$ git clone https://github.com/mrchandrabhan/revailo-takeoff.git
Cloning into 'revailo-takeoff'...
Receiving objects: 100% (152/152), done.
Resolving deltas: 100% (40/40), done.

$ terraform version
Terraform v1.17.2
on windows_amd64

$ aws --version
aws-cli/2.43.3 Python/3.14.10 Windows/11 exe/AMD64

$ aws sts get-caller-identity --region us-east-2
{
    "UserId": "REDACTED",
    "Account": "REDACTED",
    "Arn": "arn:aws:iam::REDACTED:user/revalio"
}

$ terraform -chdir=cloud init
Initializing the backend...
Finding hashicorp/archive versions matching "~> 2.7"...
Finding hashicorp/aws versions matching "~> 6.0"...
Installing hashicorp/archive v2.8.1...
Installed hashicorp/archive v2.8.1
Installing hashicorp/aws v6.75.0...
Installed hashicorp/aws v6.75.0
Terraform has been successfully initialized!
```

```text
$ terraform -chdir=cloud fmt -check -recursive
# no output; exit 0

$ terraform -chdir=cloud validate
Success! The configuration is valid.

$ git diff --check
# no output; exit 0
```

The first formatting check had identified `main.tf`; it was formatted, then the clean formatting check, validation, and Git whitespace check all completed successfully. The formatted Terraform file and generated provider lockfile were committed in `5d1669c` (`chore: format Terraform and lock provider versions`) and pushed to `main`.

## Plan and deployment

```text
$ terraform -chdir=cloud plan
Plan: 8 to add, 0 to change, 0 to destroy.

$ terraform -chdir=cloud apply
Do you want to perform these actions?
  Terraform will perform the actions described above.
  Only 'yes' will be accepted to approve.

Enter a value: yes

aws_cloudwatch_log_group.worker: Creation complete
aws_iam_role.worker: Creation complete
aws_iam_role.state_machine: Creation complete
aws_dynamodb_table.page_results: Creation complete after 29s
aws_iam_role_policy.worker: Creation complete
aws_lambda_function.worker: Creation complete after 6s
aws_iam_role_policy.state_machine: Creation complete
aws_sfn_state_machine.takeoff: Creation complete

Apply complete! Resources: 8 added, 0 changed, 0 destroyed.

Outputs:
aws_region = "us-east-2"
state_machine_arn = "arn:aws:states:us-east-2:REDACTED:stateMachine:revailo-takeoff-demo-workflow"
state_machine_name = "revailo-takeoff-demo-workflow"
state_machine_role_name = "revailo-takeoff-demo-sfn-role"
table_name = "revailo-takeoff-demo-results"
worker_log_group_name = "/aws/lambda/revailo-takeoff-demo-worker"
worker_name = "revailo-takeoff-demo-worker"
worker_role_name = "revailo-takeoff-demo-lambda-role"
```

The eight created resources are the Standard Step Functions state machine, Lambda worker, on-demand DynamoDB table, CloudWatch log group, two IAM roles, and two inline IAM policies.

## Workflow execution and replay evidence

The smoke test was run from the repository root:

```bash
bash cloud/smoke.sh
```

The generated job ID was `takeoff-demo-20261207T005857Z-4163`. The executions used different execution names but exactly the same job ID and input pages `[1,2,3]`.

First execution:

```text
execution_name=first-20261207T005857-945
execution_arn=arn:aws:states:us-east-2:REDACTED:execution:revailo-takeoff-demo-workflow:first-20261207T005857-945
execution_status=SUCCEEDED

DynamoDB Query (job_id=takeoff-demo-20261207T005857Z-4163):
Count: 3
ScannedCount: 3
Items:
  page_no=1, area_sqft=10
  page_no=2, area_sqft=20
  page_no=3, area_sqft=30

verified_rows=[(1, 10), (2, 20), (3, 30)]
```

Replay with a new execution name and the same job ID:

```text
execution_name=replay-20261207T005905-29099
execution_arn=arn:aws:states:us-east-2:REDACTED:execution:revailo-takeoff-demo-workflow:replay-20261207T005905-29099
execution_status=SUCCEEDED

DynamoDB Query (job_id=takeoff-demo-20261207T005857Z-4163):
Count: 3
ScannedCount: 3
Items:
  page_no=1, area_sqft=10
  page_no=2, area_sqft=20
  page_no=3, area_sqft=30

verified_rows=[(1, 10), (2, 20), (3, 30)]
```

**Observed result:** both executions reached `SUCCEEDED`. After each execution, a strongly consistent DynamoDB query by `job_id` returned exactly three rows: `(1,10)`, `(2,20)`, and `(3,30)`. The replay did not add rows or change values.

## Teardown and final absence checks

The user ran `terraform -chdir=cloud destroy` from the repository root on 2026-12-07 and approved the plan with `yes`.

Observed destroy plan and completion:

```text
Plan: 0 to add, 0 to change, 8 to destroy.

Destroy complete! Resources: 8 destroyed.
```

Terraform reported destruction complete for the Standard Step Functions state machine, both IAM policies, the Lambda function, both IAM roles, the CloudWatch log group, and the DynamoDB table. The state machine deletion took 1 minute 3 seconds; the table deletion took 7 seconds.

**The Terraform destroy succeeded.** The user then ran independent absence checks in `us-east-2`. All four regional service list queries returned empty output with no error, confirming no matching Step Functions state machine, Lambda function, DynamoDB table, or Lambda log group was listed.

Both IAM role lookups returned the expected `NoSuchEntity` error. The Lambda role check and the Step Functions role check were each run; the Step Functions role check was repeated once and returned the same result.

Observed commands and results:

```text
$ aws stepfunctions list-state-machines --region us-east-2 --query "stateMachines[?name=='revailo-takeoff-demo-workflow'].stateMachineArn" --output text
# empty output; no error

$ aws lambda list-functions --region us-east-2 --query "Functions[?FunctionName=='revailo-takeoff-demo-worker'].FunctionName" --output text
# empty output; no error

$ aws dynamodb list-tables --region us-east-2 --query "TableNames[?@=='revailo-takeoff-demo-results']" --output text
# empty output; no error

$ MSYS_NO_PATHCONV=1 aws logs describe-log-groups --region us-east-2 --log-group-name-prefix "/aws/lambda/revailo-takeoff-demo-worker" --query "logGroups[?logGroupName=='/aws/lambda/revailo-takeoff-demo-worker'].logGroupName" --output text
# empty output; no error

$ aws iam get-role --role-name revailo-takeoff-demo-lambda-role
An error occurred (NoSuchEntity): The role with name revailo-takeoff-demo-lambda-role cannot be found.

An error occurred (NoSuchEntity): The role with name revailo-takeoff-demo-sfn-role cannot be found.

# The Step Functions role lookup was repeated once and returned the same NoSuchEntity result.
```

The four empty regional query results and both missing IAM role lookups were observed. This independently confirms that the Step Functions state machine, Lambda function, DynamoDB table, CloudWatch log group, Lambda execution role, and Step Functions execution role are absent.

## Remaining verification and next failure test

- Terraform `fmt -check -recursive`, `validate`, `plan`, and `apply` succeeded on the user's workstation after formatting `cloud/main.tf`.
- The Standard workflow execution and same-job replay passed with the exact three expected DynamoDB records.
- `terraform destroy` completed successfully and reported 8 resources destroyed.
- Independent absence checks confirmed that the Step Functions state machine, Lambda function, DynamoDB table, CloudWatch log group, and Lambda IAM role are gone.
- Independent absence checks confirmed that both IAM roles are also gone.
- The next cloud failure test should force a Lambda timeout immediately after the conditional DynamoDB write succeeds. Step Functions may retry the task; the repeated invocation must read and validate the existing `(job_id, page_no)` result, return successfully, and leave the stored value unchanged.
