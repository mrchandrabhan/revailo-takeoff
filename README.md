# Revailo takeoff engineering assignment

Start with [`ASSIGNMENT.md`](ASSIGNMENT.md). The work is organized into the two requested parts.

## Part 1 — local takeoff investigation

- [`PART1-REPORT.md`](PART1-REPORT.md) contains the ranked findings, before/after measurements, ruled-out hypotheses, customer-success note, production follow-ups and exact reproduction commands.
- `takeoff-pipeline/` contains the repaired local pipeline, regression tests and runnable probes.

Run the local suite:

```bash
cd takeoff-pipeline
python -m pytest -q
python -m compileall -q takeoff scripts tests
python -m scripts.probes.probe_concurrency
python -m scripts.probes.probe_identity
TAKEOFF_SCHEDULER__COMPLETION_TIMEOUT_S=0.25 python -m scripts.probes.probe_completion
```

Recorded verification on the fixed tree: **36 tests passed**; compileall completed successfully; the concurrency, identity and completion probes produced the fixed results documented in [`PART1-REPORT.md`](PART1-REPORT.md).

## Part 2 — AWS workflow demo

- `cloud/` contains Terraform, the idempotent Lambda worker, an execution/replay smoke script and offline worker tests.
- [`cloud/CLOUD-PROOF.md`](cloud/CLOUD-PROOF.md) records the real AWS deployment, execution, replay, teardown and independent absence-check evidence.

Recorded verification:

- Terraform `fmt -check -recursive`, `validate`, `plan` and `apply` succeeded in the user's AWS-enabled workstation environment.
- The Standard Step Functions workflow completed successfully on its first execution and on a replay using a different execution name with the same job ID.
- Both DynamoDB queries returned exactly `(1,10)`, `(2,20)`, and `(3,30)`; the replay did not add or alter rows.
- `terraform destroy` reported **8 resources destroyed**. Follow-up AWS CLI checks found no matching state machine, Lambda function, DynamoDB table, CloudWatch log group, or either IAM role.
- The offline worker suite recorded **11 passed**. These tests complement, but do not replace, the real AWS execution evidence.

See [`cloud/CLOUD-PROOF.md`](cloud/CLOUD-PROOF.md) for captured command output and exact resource names. The optional post-write Lambda-timeout/retry failure-injection test remains a follow-up, not a claimed result.
