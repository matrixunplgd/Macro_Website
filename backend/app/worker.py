"""Background process: collect, recalculate, deliver. Run exactly one.

    python -m app.worker
"""
import logging
import time

from .collectors import collect_all
from .config import get_settings
from .db import SessionLocal
from .services import pipeline
from .services.alerts import deliver_pending, poll_telegram_links

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # URLs can contain the bot token
log = logging.getLogger("fxmi.worker")


def main() -> None:
    next_run, offset = 0.0, 0
    while True:
        with SessionLocal() as db:
            try:
                if time.monotonic() >= next_run:
                    next_run = time.monotonic() + get_settings().collect_interval_minutes * 60
                    collect_all(db)
                    pipeline.run(db)
                offset = poll_telegram_links(db, offset)
                deliver_pending(db)
            except Exception as exc:
                db.rollback()
                log.error("Worker cycle failed: %s", type(exc).__name__, exc_info=not get_settings().telegram_bot_token)
        time.sleep(15)


if __name__ == "__main__":
    main()
