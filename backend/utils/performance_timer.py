"""Lightweight performance timing utilities using time.perf_counter()."""

import time
from contextlib import contextmanager


@contextmanager
def timed_operation(label: str, collector: dict | None = None):
    """Measure elapsed milliseconds for a block of code."""
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if collector is not None:
            collector[label] = elapsed_ms
