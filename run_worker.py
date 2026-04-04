"""ARQ worker entrypoint — works around Python 3.12+ event loop deprecation."""
import asyncio
import sys

asyncio.set_event_loop(asyncio.new_event_loop())

from arq.cli import cli  # noqa: E402

sys.exit(cli())
