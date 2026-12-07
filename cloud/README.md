# Small AWS Step Functions demo

This stack provisions only a Standard Step Functions state machine, one Lambda
worker, one on-demand DynamoDB table, two scoped IAM roles/policies, and the
Lambda log group. It creates no VPC, NAT, EC2, RDS, or provisioned concurrency.

The workflow input is `{"job_id":"unique-id","pages":[1,2,3]}`. An Inline
`Map` invokes one Lambda per page. The worker writes `area_sqft = page_no * 10`
using `(job_id, page_no)` as the table key. A conditional put prevents retries
or a second execution from overwriting an existing value; on a duplicate, the
worker reads and checks the existing value before returning successfully.

## Offline worker tests

Install `cloud/requirements-dev.txt` and run `python -m pytest -q cloud/tests/test_worker.py` from the repository root. These tests check the handler contract with a fake DynamoDB table; they do not replace a deployed Step Functions run.

## Deploy and prove

From the repository root:

```bash
terraform -chdir=cloud init
terraform -chdir=cloud fmt -check -recursive
terraform -chdir=cloud validate
terraform -chdir=cloud apply
./cloud/smoke.sh
```

The smoke script starts two executions with different execution names and the
same job ID. It queries DynamoDB by partition key with a strongly consistent
read after each execution and requires exactly `(1,10)`, `(2,20)`, `(3,30)`.

## Teardown

After saving the command output in `CLOUD-PROOF.md`:

```bash
terraform -chdir=cloud destroy
```

The script deliberately does not destroy automatically so the operator can
capture the proof first. Destroy is mandatory; do not leave the stack running.

`MaxConcurrency = 3` is only a small demo setting. It does not implement the
account-wide measuring-service limit described in `PART1-REPORT.md`.
