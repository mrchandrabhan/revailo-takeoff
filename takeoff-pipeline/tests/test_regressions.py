"""Regression tests for defects discovered from the customer escalation."""

from unittest.mock import patch

from takeoff.api.schemas import build_job
from takeoff.core.errors import ProgressPublishError
from takeoff.core.models import Measurement
from takeoff.core.retry import RetryPolicy
from takeoff.scheduler import completion, dispatcher
from takeoff.scheduler.orchestrator import run_job
from takeoff.services import limiter
from takeoff.storage import repo_jobs, repo_results
from takeoff.workers import render


def test_configured_account_gate_is_shared_across_jobs():
    limiter.reset_registry()
    first = build_job("gate-a", 2)
    second = build_job("gate-b", 2)

    first_gate = dispatcher.gate_for(first)
    second_gate = dispatcher.gate_for(second)

    assert first_gate is second_gate
    assert first_gate.capacity == 10


def test_measurement_memo_identity_includes_scale():
    at_48 = build_job("scale-a", 10, scale=48, sheet_size="ARCH_D")
    at_96 = build_job("scale-b", 10, scale=96, sheet_size="ARCH_D")

    page_48 = render.render_page(at_48, 4)
    page_96 = render.render_page(at_96, 4)

    assert page_48.data != page_96.data
    assert at_48.fingerprint != at_96.fingerprint


def test_rendered_sheet_labels_are_unique_for_supported_job_size():
    labels = [render.sheet_label(page_no) for page_no in range(1, 501)]

    assert labels[0] == "A-01"
    assert labels[98] == "A-99"
    assert labels[99] == "B-01"
    assert labels[149] == "B-51"
    assert len(set(labels)) == 500


def test_retry_after_progress_failure_does_not_duplicate_page_result(db):
    job = build_job("retry-after-store", 1)
    repo_jobs.create(db, job)
    policy = RetryPolicy(max_attempts=2, base_s=0.0, cap_s=0.0, jitter=False)

    with patch(
        "takeoff.workers.page_worker.vision_client.analyze",
        return_value=Measurement(12.5),
    ), patch(
        "takeoff.workers.page_worker.progress.publish",
        side_effect=[ProgressPublishError("temporary topic outage"), None],
    ):
        succeeded = dispatcher.run_page(db, job, 1, limiter.local(1), policy)

    assert succeeded is True
    assert repo_results.count(db, job.job_id) == 1
    assert repo_jobs.get(db, job.job_id)["pages_done"] == 1


def test_failed_pages_are_terminal_for_completion():
    row = {"pages_done": 96, "pages_failed": 1, "total_pages": 97}

    assert completion.is_settled(row) is True


def test_job_with_known_corrupt_page_finishes_with_terminal_counts(db):
    with patch(
        "takeoff.workers.page_worker.vision_client.analyze",
        return_value=Measurement(12.5),
    ), patch("takeoff.workers.page_worker.progress.publish"):
        row = run_job(db, "corrupt-page-job", 97)

    assert row["status"] == "complete"
    assert row["pages_done"] == 96
    assert row["pages_failed"] == 1
