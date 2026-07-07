# backend/core/utils/retry.py
import time
from functools import wraps
from typing import Callable, List

def retry(max_attempts: int, backoff: List[int]):
    """重试装饰器"""
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt < max_attempts:
                        wait_time = backoff[attempt] if attempt < len(backoff) else backoff[-1]
                        time.sleep(wait_time)
                    else:
                        raise e
        return wrapper
    return decorator