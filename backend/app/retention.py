"""Independent retention maintenance process and one-shot service entry point."""

import argparse
import logging
import time

from .config import settings
from .services.storage import sweep

log = logging.getLogger("mozhipin.retention")


def main():
    parser = argparse.ArgumentParser(description="Purge expired private data")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single sweep and exit nonzero on error",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    settings.media.mkdir(mode=0o700, parents=True, exist_ok=True)
    settings.media.chmod(0o700)
    if args.once:
        try:
            sweep()
        except Exception as exc:
            log.error("Retention sweep failed (%s)", type(exc).__name__)
            raise SystemExit(1) from None
        return
    while True:
        try:
            sweep()
        except Exception as exc:
            log.error("Retention sweep failed (%s); retry pending", type(exc).__name__)
        time.sleep(900)


if __name__ == "__main__":
    main()
