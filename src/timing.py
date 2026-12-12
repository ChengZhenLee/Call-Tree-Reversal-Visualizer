import time
from functools import wraps


lastDecisionTime = None


def timed(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        global lastDecisionTime
        start = time.perf_counter()
        try:
            return func(*args, **kwargs)
        finally:
            lastDecisionTime = time.perf_counter() - start

    return wrapper