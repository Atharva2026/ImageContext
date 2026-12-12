"""Standalone worker: `python -m app.worker` (run the API with WORKER_ENABLED=false)."""

import asyncio
import signal

from app.core.logging import log
from app.db.session import dispose_engine
from app.worker.queue import Worker


async def main() -> None:
    worker = Worker()
    worker.start()
    log.info("worker started")
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    await stop.wait()
    await worker.shutdown()
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
