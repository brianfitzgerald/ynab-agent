from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep, time
from typing import TypeVar

T = TypeVar("T")
logger = logging.getLogger(__name__)


def default_cache_dir() -> Path:
    cache_home = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache"))
    return cache_home / "ynab-agent"


def default_state_path() -> Path:
    return default_cache_dir() / "rate-limit.json"


@dataclass(frozen=True)
class YnabRateLimiter:
    max_requests: int = 200
    window_seconds: int = 3600
    reserve_requests: int = 5
    state_path: Path | None = None

    @property
    def usable_requests(self) -> int:
        return self.max_requests - self.reserve_requests

    def run(self, call: Callable[[], T]) -> T:
        self.wait_for_slot()
        return call()

    def wait_for_slot(self) -> None:
        while True:
            timestamps = self._active_timestamps()
            if len(timestamps) < self.usable_requests:
                timestamps.append(time())
                self._save(timestamps)
                logger.info(
                    "ynab_rate_limit_slot_recorded active_requests=%s usable_limit=%s "
                    "capacity_remaining=%s",
                    len(timestamps),
                    self.usable_requests,
                    self.usable_requests - len(timestamps),
                )
                return

            wait_seconds = timestamps[0] + self.window_seconds - time() + 1
            logger.warning(
                "ynab_rate_limit_wait active_requests=%s usable_limit=%s wait_seconds=%.0f",
                len(timestamps),
                self.usable_requests,
                max(wait_seconds, 1),
            )
            sleep(max(wait_seconds, 1))

    def wait_after_429(self) -> None:
        timestamps = self._active_timestamps()
        if not timestamps:
            logger.warning("ynab_429_wait_no_local_state wait_seconds=60")
            sleep(60)
            return
        wait_seconds = timestamps[0] + self.window_seconds - time() + 1
        logger.warning(
            "ynab_429_wait active_requests=%s usable_limit=%s wait_seconds=%.0f",
            len(timestamps),
            self.usable_requests,
            max(wait_seconds, 60),
        )
        sleep(max(wait_seconds, 60))

    def state_summary(self) -> dict[str, int | str]:
        timestamps = self._active_timestamps()
        next_slot_seconds = 0
        if timestamps:
            next_slot_seconds = max(int(timestamps[0] + self.window_seconds - time() + 1), 0)
        return {
            "state_path": str(self.state_path or default_state_path()),
            "active_requests": len(timestamps),
            "usable_limit": self.usable_requests,
            "capacity_remaining": self.usable_requests - len(timestamps),
            "next_slot_seconds": next_slot_seconds,
        }

    def _active_timestamps(self) -> list[float]:
        now = time()
        return [
            timestamp
            for timestamp in self._load()
            if timestamp > 0 and now - timestamp < self.window_seconds
        ]

    def _load(self) -> list[float]:
        path = self.state_path or default_state_path()
        try:
            data = json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        return [float(item) for item in data if isinstance(item, int | float)]

    def _save(self, timestamps: list[float]) -> None:
        path = self.state_path or default_state_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(f".{monotonic():.0f}.tmp")
        tmp_path.write_text(json.dumps(timestamps))
        tmp_path.replace(path)
