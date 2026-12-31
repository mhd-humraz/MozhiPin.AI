"""Independent retention maintenance process."""
import logging
import time

from .config import settings
from .services.storage import sweep

log = logging.getLogger("mozhipin.retention")


def main():
    logging.basicConfig(level=logging.INFO)
    settings.media.mkdir(mode=0o700, parents=True, exist_ok=True)
    while True:
        try:
            sweep()
        except Exception as exc:
            log.error("Retention sweep failed (%s); retry pending", type(exc).__name__)
        time.sleep(900)


if __name__ == "__main__":
    main()
