"""Probe memo identity and sheet-label collisions across a 500-page set.

Run from takeoff-pipeline/: python -m scripts.probes.probe_identity
"""

from collections import Counter

from takeoff.api.schemas import build_job
from takeoff.cache import memo
from takeoff.core.models import Measurement
from takeoff.workers import render


def main():
    memo.clear()
    at_48 = build_job("scale-48", 500, scale=48, sheet_size="ARCH_D")
    at_96 = build_job("scale-96", 500, scale=96, sheet_size="ARCH_D")
    page_48 = render.render_page(at_48, 4)
    page_96 = render.render_page(at_96, 4)
    key_48 = memo.key_for(at_48, page_48)
    key_96 = memo.key_for(at_96, page_96)
    memo.put(key_48, Measurement(123.45))
    stale = memo.get(key_96)

    labels = [render.sheet_label(page_no) for page_no in range(1, 501)]
    duplicates = sorted(label for label, count in Counter(labels).items() if count > 1)
    print(
        {
            "scale_48_and_96_same_memo_key": key_48 == key_96,
            "scale_96_cache_hit_area": None if stale is None else stale.area_sqft,
            "unique_labels_for_500_pages": len(set(labels)),
            "duplicate_labels": duplicates,
            "sample_labels": {page: render.sheet_label(page) for page in (99, 100, 150, 199, 200, 299, 300, 399, 400, 499, 500)},
        }
    )


if __name__ == "__main__":
    main()
