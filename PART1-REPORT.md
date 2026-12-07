# Part 1 — Takeoff escalation investigation

## Executive summary

I found five confirmed defects in the supplied local reproduction. Three can corrupt displayed or stored takeoff totals; one causes intermittent throttling under overlapping jobs; one prevents jobs with a known bad page from reaching a terminal state. The original 28-test suite passed, but it did not exercise these failure modes. I added regression tests that fail against the original implementation and pass after the fixes.

The evidence below comes from this repository's deterministic/local fixtures and controlled fault injection. There were no production job IDs, customer PDFs, or production telemetry in the assignment, so I cannot claim that a particular customer total was affected or that a production deployment is fixed.

## Findings ranked by customer impact

### 1. Measurement memo identity omits drawing scale — incorrect values can be reused

**Reproduction.** `schemas.set_fingerprint()` originally hashed only `sheet_size` and `total_pages`. The memo key is `fingerprint:page_no`. But `render.render_page()` includes `job.scale` in the bytes sent to the vision service. Two sets with the same sheet size and page count but different scales therefore had different rendered inputs and the same memo key. The one-hour memo TTL made the bad reuse window meaningful.

The `probe_identity` script reproduced this with scale 48 and scale 96: the original implementation reported the same memo key and returned the seeded scale-48 memo value `123.45` for the scale-96 page. After the fix, the keys differ and the scale-96 lookup misses. The test also verifies that the rendered input bytes differ.

**Fix.** Include scale in the set fingerprint while preserving stable fingerprints for re-uploads with the same sheet size, scale and page count.

**Why the pattern fits.** It affects accounts that re-run or revise the same-sized plan set at a different scale while an earlier memo entry is still live. Uploads that do not change scale continue to get the intended cache hit. The former re-upload test checked only same-scale stability, so it could not find this omission.

**Observed before → after.** `same_memo_key=True`, seeded value `123.45` returned → `same_memo_key=False`, no cache hit (`None`).

### 2. Sheet labels collide in 100-page series — pages can share rendered bytes

**Reproduction.** The original label formula used `page_no % (SHEETS_PER_SERIES - 1)`, even though each later series spans 100 page numbers. Page 99 became `A-00`; pages 100 and 199 both became `B-01`; pages 200 and 299 both became `C-02`; pages 300 and 399 both became `D-03`; pages 400 and 499 both became `E-04`. Since the renderer derives page bytes from the label, each collision can make distinct pages look identical to the measurement service and memo.

`python -m scripts.probes.probe_identity` found **496 unique labels among 500 pages** in the original code (four duplicate labels). The corrected code produces **500 unique labels among 500 pages**, with page 99 `A-99`, page 100 `B-01`, page 150 `B-51`, and page 199 `B-100`.

**Fix.** Compute the series index from the 100-page boundary and the one-based page number within that series. This preserves the documented examples and produces unique labels over the supported 1–500 page range.

**Why the pattern fits.** The issue is most visible in long plan sets crossing series boundaries. Shorter jobs may never encounter a duplicate label, and the existing render test checked stability for one page rather than uniqueness across the supported range.

**Observed before → after.** `496 / 500` unique labels, four collisions → `500 / 500` unique labels, zero collisions.

### 3. A progress-event retry can store one logical page more than once

**Reproduction.** `process_page()` persisted the measurement and incremented `jobs.pages_done`, then published the progress event. The publisher deliberately fails with a 4% probability. `ProgressPublishError` is transient, so the dispatcher retries the whole page. Each invocation gets a different receipt (the receipt includes the invocation ID), and the result table originally enforced uniqueness only on that receipt. The retry therefore inserted another row for the same `(job_id, page_no)` and incremented the completed counter again.

The regression test injects one progress-publish failure after the first write. Against the original code it observes **2 result rows and `pages_done=2` for a one-page job**. The fixed code observes **1 result row and `pages_done=1`**.

**Fix.** Add a unique `(job_id, page_no)` constraint/index while keeping invocation receipts for traceability. On local database initialization, the upgrade keeps the earliest row for any legacy duplicate page before creating that index. Insert the result and increment `pages_done` in the same database transaction. A repeated delivery becomes a no-op; the transaction also prevents a crash between result persistence and counter increment from leaving the two out of sync. The storage tests cover both idempotency and rollback when the counter update fails.

**Why the pattern fits.** The failure is probabilistic and occurs after the expensive measurement has already succeeded. More pages create more opportunities for a progress-publish failure; a retry after storage is what causes the over-count. The original receipt test correctly checked that invocation IDs differ, but it did not test idempotency at the logical page level. The original suite also did not inject a progress failure after the database write.

**Observed before → after.** One logical page: `2` result rows / `2` done → `1` result row / `1` done.

### 4. The configured shared vision gate is in the wrong settings section

**Reproduction.** `settings.toml` placed `shared_gate = true` under `[vision]`, while `flags.SHARED_GATE` reads `[flags]`. The flag therefore remained off and `dispatcher.gate_for()` created a separate 10-slot semaphore for each job. The vision fixture enforces a maximum of ten concurrent calls across all callers.

The deterministic concurrency probe starts 20 callers simultaneously, split across two jobs, against a controlled service with a hard limit of 10. Original code: the jobs did not share a gate, **10 calls were throttled and 10 accepted**. Fixed local code: the jobs share one gate, **0 calls were throttled and all 20 were accepted**, with peak in-flight calls held at 10.

**Fix.** Put the flag under `[flags]` and make the safe default `shared_gate=true`. The local registry now returns the same named gate to every job in the process.

**Why the pattern fits.** A single job is limited to ten calls and can look healthy. Two or more overlapping jobs can independently admit ten each and exceed the service-wide limit. This naturally appears more often for larger accounts and during busier periods, while a dashboard that only checks process health can remain green. The original limiter unit test verifies that one gate bounds its callers; it does not verify that distinct jobs obtain the same gate.

**Observed before → after.** Two jobs / 20 simultaneous calls: `10` throttled → `0` throttled; accepted calls `10` → `20`; peak in-flight remained `10`.

**Important production boundary.** This is a process-local fix for the local harness, not a cross-Lambda or cross-environment limiter. A Python semaphore cannot coordinate independent Lambda execution environments. The assignment README says production uses a DynamoDB token table; I did not inspect or deploy that production mechanism. I would verify that all jobs and application environments acquire from the same account-scoped pool before concluding the real account-wide limit is protected.

### 5. Completion ignores terminal failures

**Reproduction.** `completion.is_settled()` originally returned true only when `pages_done == total_pages`. The renderer deliberately rejects every 97th page as corrupt, and the dispatcher increments `pages_failed` for a permanent failure. With a 97-page job and the progress publisher neutralized to isolate this defect, the original run ended `stuck` with **96 done, 1 failed, 97 total**. The fixed run ends `complete` with the same terminal counts.

**Fix.** Settle when `pages_done + pages_failed >= total_pages`. A failed page remains visibly failed; the fix does not pretend it was measured successfully.

**Why the pattern fits.** This only appears when a job contains a page that permanently fails (the fixture makes that happen on page 97) and no duplicate retry counter increment accidentally masks it. Happy-path jobs have `pages_done == total_pages`, so existing small-job completion tests pass. The duplicate-counter issue above could sometimes mask this defect by inflating `pages_done`; the completion probe suppresses progress failures so the two defects can be measured independently.

**Observed before → after.** `stuck (96 done, 1 failed)` → `complete (96 done, 1 failed)`.

## Reproduction and verification commands

Commands below assume the repository root is the current directory and Python 3.8+ is installed. The `bc6dbc4` commit is the untouched import of the supplied candidate. The next commit (`9bd8567`) adds the initial regression tests without changing production code. The commands below copy the complete, current regression harness into an untouched worktree so they can be rerun from a clean candidate snapshot.

```bash
# Run from the working repository root and retain this absolute path.
REPO_ROOT="$(pwd)"
git worktree add --detach /tmp/revailo-original bc6dbc4
cd /tmp/revailo-original/takeoff-pipeline
python -m pytest -q
# Observed: 28 passed

# Copy the new regression suite and diagnostic probes into the untouched tree.
cp "$REPO_ROOT/takeoff-pipeline/tests/test_regressions.py" tests/test_regressions.py
mkdir -p scripts/probes
cp "$REPO_ROOT"/takeoff-pipeline/scripts/probes/*.py scripts/probes/
TAKEOFF_SCHEDULER__COMPLETION_TIMEOUT_S=0.25 python -m pytest -q tests/test_regressions.py
# Observed against original implementation: 6 failed

python -m scripts.probes.probe_concurrency
# Original: jobs_share_same_gate=False, throttled_calls=10, accepted_calls=10
python -m scripts.probes.probe_identity
# Original: same memo key; scale-96 reads 123.45; 496 unique labels
TAKEOFF_SCHEDULER__COMPLETION_TIMEOUT_S=0.25 python -m scripts.probes.probe_completion
# Original: stuck, 96 done, 1 failed, 97 total
```

On the fixed tree:

```bash
cd takeoff-pipeline
python -m pytest -q
# Observed: 36 passed
python -m compileall -q takeoff scripts tests
python -m scripts.probes.probe_concurrency
# Fixed: jobs_share_same_gate=True, throttled_calls=0, accepted_calls=20
python -m scripts.probes.probe_identity
# Fixed: different memo keys, no stale cache hit, 500 unique labels
TAKEOFF_SCHEDULER__COMPLETION_TIMEOUT_S=0.25 python -m scripts.probes.probe_completion
# Fixed: complete, 96 done, 1 failed, 97 total
python -m scripts.run_job --pages 12 --job-id verification-cli
# Observed: complete, 12 done, 0 failed
cd ..
python -m pytest -q cloud/tests/test_worker.py
# Observed: 11 passed (offline fake-DynamoDB contract and input-validation cases, not an AWS execution)
```

The retry-after-write regression is deterministic in `tests/test_regressions.py::test_retry_after_progress_failure_does_not_duplicate_page_result`. The transaction rollback and duplicate-delivery checks are in `tests/test_storage.py::test_result_and_done_counter_are_atomic_and_idempotent` and `tests/test_storage.py::test_result_insert_rolls_back_if_counter_update_fails`.

## Ruled out

- **The vision dependency's concurrency enforcement.** I left `takeoff/services/vision.py` unchanged. Its lock-protected in-flight count rejects calls above `MAX_CONCURRENT = 10` and decrements in a `finally` block. The observed excess is caused by callers using separate gates, not by a slot leak in that dependency.
- **The gate primitive itself.** `python -m pytest -q tests/test_limiter.py` passes. In particular, `test_gate_bounds_concurrency` drives 12 threads through a 3-slot gate and confirms peak concurrency is 3. The problem was that different jobs were not asking for the same gate.
- **Retry backoff growth.** `python -m pytest -q tests/test_scheduler.py::test_backoff_grows_and_is_capped` passes. The backoff sequence is bounded; it does not address duplicate writes after a retry.
- **TTL expiry.** `python -m pytest -q tests/test_cache.py::test_ttl_cache_expires` passes. The cache expires entries as configured; it was given an incomplete identity for scale-sensitive data.
- **The corrupt-page fixture.** `python -m pytest -q tests/test_worker.py::test_corrupt_page_is_rejected` passes. The fixture's permanent failure on multiples of 97 is intentional; the completion counter was wrong to ignore that terminal outcome.
- **Lost updates from concurrent counter writes.** `python -m pytest -q tests/test_storage.py::test_increment_done_is_exact_under_contention` passes (32 threads × 25 increments = 800). The reproduced over-count was a duplicate logical page being counted twice, not a lost update inside the counter update.
- **Totals aggregation.** `python -m pytest -q tests/test_totals.py` confirms totals are the sum of stored result rows. The inflation originates upstream when duplicate rows are persisted; the aggregator faithfully sums them.

The disabled `legacy_runner` path remains a known limitation: if re-enabled, it constructs its own per-job gate and would need to be wired to the shared limiter before use. The supplied configuration has it disabled; I did not enable it as a workaround.

## Cross-environment limiter and Lambda-specific changes

For the real account-wide limit, I would use one shared, account-scoped lease/token pool in DynamoDB (or a central limiter service) consumed by every job and every application environment. One implementation is ten lease records keyed by account and slot. Acquisition must use a conditional write that succeeds only when a slot is unleased or its lease has expired; the record should carry an owner ID, lease expiry and fencing/version token. A worker renews while using the slot and releases it with a condition on its owner/token. Callers that cannot acquire a slot wait with jittered backoff. TTL can clean up old records, but TTL deletion by itself is not a lock protocol. All Lambda environments must point to the same table/pool; a per-execution Step Functions `MaxConcurrency` value is not sufficient.

When moving these local fixes to per-page Lambda workers:

- Replace the process-local Python gate with the shared lease/token mechanism above.
- Replace the SQLite `(job_id, page_no)` unique index with a DynamoDB composite key of `job_id` and `page_no`, and use a conditional `PutItem` so a retry cannot create or overwrite a second logical page result.
- Replace the SQLite transaction that persists the page and increments `pages_done` with a DynamoDB `TransactWriteItems` operation containing a conditional page write and the corresponding counter update. Alternatively, derive completion from durable per-page terminal states rather than trusting a non-idempotent increment.
- Keep scale in the stable set fingerprint and memo key; use a shared memo store (as production does) with the same complete identity and expiry semantics.
- The label calculation and the rule that both successes and permanent failures are terminal are portable to Lambda, but their page state/counters must be updated idempotently in DynamoDB.

The separate Part 2 demo intentionally uses `MaxConcurrency = 3` only to limit that one demonstration Map. It is not a substitute for the shared ten-call limiter.

## Customer-success note

> We investigated the reports and found several ways a drawing could be counted incorrectly, especially when a set is re-run at a different scale, when a large set crosses a sheet-label boundary, or when a temporary update has to be retried. We have corrected these issues in the candidate build and added tests for them. This build has not yet been deployed to your account, so please do not treat this investigation as confirmation that a production result has already been corrected. Before relying on a new total, we will confirm the corrected version is live and re-run or compare the affected takeoffs. Pages that cannot be read will be identified as failed rather than leaving the whole job waiting indefinitely.

## Confidence, remaining suspicion, and next observation

I have **high confidence that the five defects exist in the supplied local reproduction**: each has a failing original-code regression or a controlled before/after probe, and all 36 tests pass after the fixes. I have **low confidence that this is a complete production diagnosis**, because the escalation contains no job IDs, source plan sets, production logs, or release diff. I also cannot confirm whether the production DynamoDB token-table implementation is correctly shared across every Lambda environment.

The next checks would be (1) compare production 429/throttle and retry metrics by account and time window, (2) inspect the deployed feature-flag values and token-table keys/lease acquisition across environments, and (3) re-run one affected drawing at two known scales and compare page-level inputs/results. **One observation that would change my diagnosis:** if CloudWatch showed no increase in vision 429s or retries during the reported slow mornings, I would downgrade the shared-limiter issue as the explanation for that symptom and investigate Lambda cold starts or storage latency next.
