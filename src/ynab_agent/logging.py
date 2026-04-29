from __future__ import annotations

import logging
from pathlib import Path

from ynab_agent.rate_limit import default_cache_dir


def log_path() -> Path:
    return default_cache_dir() / "ynab-agent.log"


def configure_logging() -> None:
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

