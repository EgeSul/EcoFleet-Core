import math
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict


class SlidingWindowLimiter:
    """Anahtar başına kayan pencere sınırlayıcı. Yalnızca bu süreç içinde geçerlidir."""

    def __init__(self) -> None:
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int) -> bool:
        """Denemeyi kaydeder. Pencere içindeki deneme sayısı limite ulaştıysa False döner."""
        now = time.monotonic()
        with self._lock:
            events = self._events[key]
            while events and now - events[0] > window_seconds:
                events.popleft()
            if len(events) >= limit:
                return False
            events.append(now)
            return True

    def retry_after(self, key: str, window_seconds: int) -> int:
        """Pencerede en eski denemenin düşüp bir yer açılmasına kalan saniye (en az 1)."""
        now = time.monotonic()
        with self._lock:
            events = self._events.get(key)
            if not events:
                return 1
            remaining = window_seconds - (now - events[0])
        return max(1, math.ceil(remaining))

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


login_limiter = SlidingWindowLimiter()
reset_limiter = SlidingWindowLimiter()
