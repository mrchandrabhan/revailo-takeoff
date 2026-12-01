import sqlite3

from ..core import clock


def record(db, receipt, job_id, page_no, area_sqft, source="vision"):
    """Store the first result for a page. Returns False for a repeated delivery.

    Invocation receipts remain unique for tracing, while the database
    constraint on (job_id, page_no) makes retries idempotent.
    """
    try:
        db.execute(
            "INSERT INTO results (receipt, job_id, page_no, area_sqft, source) "
            "VALUES (?, ?, ?, ?, ?)",
            (receipt, job_id, page_no, area_sqft, source),
        )
        return True
    except sqlite3.IntegrityError:
        return False


def record_and_increment_done(db, receipt, job_id, page_no, area_sqft, source="vision"):
    """Atomically persist a page's first result and advance its job counter.

    The result uniqueness check and counter update share one transaction. A
    replay after a worker crash therefore observes either both operations or
    neither, never a stored result with a permanently missing done increment.
    """
    with db.tx() as cur:
        cur.execute(
            "INSERT OR IGNORE INTO results (receipt, job_id, page_no, area_sqft, source) "
            "VALUES (?, ?, ?, ?, ?)",
            (receipt, job_id, page_no, area_sqft, source),
        )
        stored = cur.rowcount == 1
        if stored:
            updated = cur.execute(
                "UPDATE jobs SET pages_done = pages_done + 1, updated_at = ? "
                "WHERE job_id = ?",
                (clock.stamp(), job_id),
            ).rowcount
            if updated != 1:
                raise RuntimeError("cannot increment completion for unknown job {!r}".format(job_id))
    return stored


def rows(db, job_id):
    return db.query(
        "SELECT page_no, area_sqft FROM results WHERE job_id = ? ORDER BY page_no", (job_id,)
    )


def count(db, job_id):
    return db.query_one("SELECT COUNT(*) FROM results WHERE job_id = ?", (job_id,))[0]


def sum_area(db, job_id):
    return db.query_one(
        "SELECT COALESCE(SUM(area_sqft), 0) FROM results WHERE job_id = ?", (job_id,)
    )[0]
