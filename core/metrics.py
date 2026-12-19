"""Basit HTTP metrikleri (Prometheus metin biçimi). Yalnızca düşük kardinaliteli etiketler kullanılır."""
import threading
from typing import Dict, Tuple

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)
KNOWN_METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}


class HttpMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._counts: Dict[Tuple[str, str], int] = {}
            self._buckets = [0] * len(BUCKETS)
            self._sum = 0.0
            self._count = 0

    def observe(self, method: str, status: int, seconds: float) -> None:
        method = method if method in KNOWN_METHODS else "OTHER"
        with self._lock:
            key = (method, str(status))
            self._counts[key] = self._counts.get(key, 0) + 1
            self._sum += seconds
            self._count += 1
            for index, bound in enumerate(BUCKETS):
                if seconds <= bound:
                    self._buckets[index] += 1

    def render(self) -> str:
        with self._lock:
            lines = [
                "# HELP ecofleet_http_requests_total Toplam HTTP istek sayısı",
                "# TYPE ecofleet_http_requests_total counter",
            ]
            for (method, status), value in sorted(self._counts.items()):
                lines.append(f'ecofleet_http_requests_total{{method="{method}",status="{status}"}} {value}')
            lines += [
                "# HELP ecofleet_http_request_duration_seconds İstek süresi",
                "# TYPE ecofleet_http_request_duration_seconds histogram",
            ]
            for bound, value in zip(BUCKETS, self._buckets, strict=True):
                lines.append(f'ecofleet_http_request_duration_seconds_bucket{{le="{bound}"}} {value}')
            lines.append(f'ecofleet_http_request_duration_seconds_bucket{{le="+Inf"}} {self._count}')
            lines.append(f"ecofleet_http_request_duration_seconds_sum {self._sum:.6f}")
            lines.append(f"ecofleet_http_request_duration_seconds_count {self._count}")
            return "\n".join(lines) + "\n"


http_metrics = HttpMetrics()
