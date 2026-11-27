"""Small JSON file cache stored below AstrBot's data directory."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any


class JsonCache:
    """A URL keyed cache that survives plugin reloads and upgrades."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.root / f"{digest}.json"

    def get(self, key: str, *, now: float | None = None) -> dict[str, Any] | None:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if float(payload.get("expires_at", 0)) <= (time.time() if now is None else now):
            return None
        return payload

    def set(self, key: str, value: dict[str, Any], ttl: int, *, now: float | None = None) -> None:
        current = time.time() if now is None else now
        payload = {**value, "stored_at": current, "expires_at": current + max(0, ttl)}
        path = self._path(key)
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        temp.replace(path)

    def clear(self) -> int:
        removed = 0
        for path in self.root.glob("*.json"):
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
        return removed
