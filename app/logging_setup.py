"""Why: provide consistent logging across modules."""
from __future__ import annotations

import logging


def setup_logging() -> None:
    """Configure root logging."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
