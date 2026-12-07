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

## Part 2 — AWS workflow demo

- `cloud/` contains Terraform, the idempotent Lambda worker, an execution/replay smoke script and offline worker tests.
- [`cloud/CLOUD-PROOF.md`](cloud/CLOUD-PROOF.md) records the exact environment blocker. The Terraform stack was **not** applied; there is no claimed AWS execution or teardown evidence. The current environment preflight is documented in `cloud/CLOUD-PROOF.md` (Terraform/AWS CLI unavailable; no AWS credentials or identity).

From the repository root, install the offline test dependencies and run the worker tests:

```bash
python -m pip install -r cloud/requirements-dev.txt
python -m pytest -q cloud/tests/test_worker.py
```

A real AWS run still requires Terraform, AWS CLI, configured credentials and the apply/run/query/destroy evidence specified in `cloud/CLOUD-PROOF.md`.
