"""Why: isolate link detection rules for moderation."""
from __future__ import annotations

import re

ALLOWED_TELEGRAM_DOMAINS = ("t.me", "telegram.me", "tg://")
URL_PATTERN = re.compile(r"(?i)(https?://\S+|www\.\S+|\b\w+\.\w{2,}\b)")


def contains_forbidden_link(text: str) -> bool:
    """Return True if text contains a non-telegram external link."""
    for match in URL_PATTERN.finditer(text):
        url = match.group(0)
        lower_url = url.lower()
        if lower_url.startswith("@"):  # mentions are fine
            continue
        if any(domain in lower_url for domain in ALLOWED_TELEGRAM_DOMAINS):
            continue
        return True
    return False
