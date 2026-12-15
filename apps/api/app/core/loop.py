"""Event loop factory for uvicorn.

psycopg's async mode cannot run on Windows' default ProactorEventLoop, so we always use the
SelectorEventLoop. On Linux (CI, production) this is already the default.
Used via: uvicorn app.main:app --loop app.core.loop:selector_event_loop
"""

import asyncio


def selector_event_loop() -> asyncio.AbstractEventLoop:
    return asyncio.SelectorEventLoop()
