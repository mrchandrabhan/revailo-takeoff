"""Measure whether two jobs can exceed the shared vision call limit.

Twenty callers (ten from each job) start together against a deterministic
service stand-in with a hard limit of ten concurrent requests. This does not
call the external vision service or AWS.
Run from takeoff-pipeline/: python -m scripts.probes.probe_concurrency
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from takeoff.api.schemas import build_job
from takeoff.scheduler import dispatcher
from takeoff.services import limiter, vision


def main():
    limiter.reset_registry()
    gates = [
        dispatcher.gate_for(build_job("parallel-a", 10, sheet_size="ARCH_C")),
        dispatcher.gate_for(build_job("parallel-b", 10, sheet_size="ARCH_D")),
    ]
    start = threading.Barrier(20)
    lock = threading.Lock()
    state = {"active": 0, "peak": 0, "throttled": 0}

    def service_call():
        with lock:
            if state["active"] >= vision.MAX_CONCURRENT:
                state["throttled"] += 1
                raise vision.Throttled("controlled account-wide limit")
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        try:
            # Hold admitted slots so all callers from both jobs contend.
            time.sleep(0.1)
        finally:
            with lock:
                state["active"] -= 1

    def caller(gate):
        start.wait()
        with gate:
            try:
                service_call()
                return "accepted"
            except vision.Throttled:
                return "throttled"

    with ThreadPoolExecutor(max_workers=20) as pool:
        outcomes = list(pool.map(caller, [gates[0]] * 10 + [gates[1]] * 10))

    print(
        {
            "account_limit": vision.MAX_CONCURRENT,
            "jobs_share_same_gate": gates[0] is gates[1],
            "peak_in_flight": state["peak"],
            "throttled_calls": state["throttled"],
            "accepted_calls": outcomes.count("accepted"),
        }
    )


if __name__ == "__main__":
    main()
