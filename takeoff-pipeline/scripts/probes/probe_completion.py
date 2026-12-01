"""Probe whether a job settles when one known-corrupt page fails.

Run from takeoff-pipeline/ with a short diagnostic deadline:
TAKEOFF_SCHEDULER__COMPLETION_TIMEOUT_S=0.25 python -m scripts.probes.probe_completion
The progress publisher is neutralized so its independent retry defect cannot
mask the completion predicate under test.
"""

from unittest.mock import patch

from takeoff.scheduler.orchestrator import run_job
from takeoff.storage.db import Database


def main():
    db = Database()
    try:
        with patch("takeoff.workers.page_worker.progress.publish"):
            row = run_job(db, "completion-probe", 97)
        print(
            {
                "status": row["status"],
                "pages_done": row["pages_done"],
                "pages_failed": row["pages_failed"],
                "total_pages": row["total_pages"],
            }
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
