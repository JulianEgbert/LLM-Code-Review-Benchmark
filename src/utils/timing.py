"""Simple timing utilities: decorator and context manager.

Provides:
- ``time_it``: decorator that logs how long a function took.
- ``timed_block``: context manager to measure arbitrary code blocks.

Usage examples:
```
from src.utils.timing import time_it, timed_block

@time_it("expensive_operation")
def expensive_operation(n):
    # ...
    pass

with timed_block("part-of-work"):
    # do something
    pass
```
"""

from __future__ import annotations

import functools
import logging
import time
from contextlib import contextmanager
from typing import Callable

__all__ = ["time_it", "timed_block"]

_logger = logging.getLogger(__name__)


def time_it(label: str | None = None, log_level: int = logging.INFO, logger: logging.Logger | None = None):
    """Decorator to measure execution time of a function and log it.

    Args:
        label: Optional label to identify the timer in the log. If omitted,
            the function's module and qualified name will be used.
        log_level: Logging level to use when reporting the elapsed time.
        logger: Optional logger instance. If omitted, the module logger is used.

    Returns:
        A decorator that logs elapsed time when the function finishes.
    """

    def decorator(func: Callable):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                end = time.perf_counter()
                elapsed = end - start
                name = label or f"{func.__module__}.{func.__qualname__}"
                log = logger or _logger
                log.log(log_level, "%s took %.2f s", name, elapsed)

        return wrapper

    return decorator


@contextmanager
def timed_block(label: str = "block", log_level: int = logging.INFO, logger: logging.Logger | None = None):
    """Context manager that logs the time spent inside the block.

    Example:
        with timed_block("db-load"):
            load_data()
    """
    start = time.perf_counter()
    try:
        yield
    finally:
        elapsed = time.perf_counter() - start
        log = logger or _logger
        log.log(log_level, "%s took %.2f s", label, elapsed)
