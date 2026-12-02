"""Retry con attesa crescente per gli errori temporanei (es. database occupato)."""
import functools
import logging
import time

from sqlalchemy.exc import OperationalError

log = logging.getLogger(__name__)


def retry(times: int = 3, delay: float = 0.5, exceptions=(OperationalError,)):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, times + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    if attempt == times:
                        raise
                    wait = delay * 2 ** (attempt - 1)  # 0.5s, 1s, 2s...
                    log.warning("Tentativo %s/%s fallito (%s), riprovo tra %.1fs", attempt, times, exc, wait)
                    time.sleep(wait)
        return wrapper
    return decorator
