"""Windows compatibility for psycopg 3 async connections."""

from __future__ import annotations

import asyncio
import sys


def use_selector_event_loop() -> None:
    """Select ``SelectorEventLoop`` on Windows (psycopg 3 requirement)."""
    if sys.platform.startswith("win"):
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
