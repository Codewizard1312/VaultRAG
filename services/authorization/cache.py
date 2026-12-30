"""Authorization-aware in-memory cache with policy/version-keyed isolation."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from typing import Any


class AuthorizationAwareCache:
    """Bounded LRU/TTL cache keyed by tenant, principal scope, policy version, and document versions.

    Any permission mutation, group change, or document update MUST call invalidate_all()
    or increment policy_version so stale entries can never be served.
    """

    def __init__(self, max_entries: int = 256, ttl_seconds: int = 120) -> None:
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._store: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.invalidations = 0

    @staticmethod
    def build_key(
        *,
        tenant_id: str,
        user_id: str,
        scope_fingerprint: str,
        policy_version: int,
        query: str,
        params: dict[str, Any] | None = None,
    ) -> str:
        canonical = {
            "t": tenant_id,
            "u": user_id,
            "s": scope_fingerprint,
            "pv": policy_version,
            "q": " ".join(query.lower().strip().split()),
            "p": params or {},
        }
        return hashlib.sha256(
            json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.misses += 1
                return None
            expires_at, value = entry
            if now > expires_at:
                del self._store[key]
                self.misses += 1
                return None
            self._store.move_to_end(key)
            self.hits += 1
            return value

    def set(self, key: str, value: Any) -> None:
        expires_at = time.monotonic() + self._ttl_seconds
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (expires_at, value)
            while len(self._store) > self._max_entries:
                self._store.popitem(last=False)

    def invalidate_all(self) -> int:
        with self._lock:
            count = len(self._store)
            self._store.clear()
            self.invalidations += 1
            return count

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "entries": len(self._store),
                "hits": self.hits,
                "misses": self.misses,
                "invalidations": self.invalidations,
            }
