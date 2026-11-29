"""Operational commands: python -m app.cli {migrate,init,reset}."""

import argparse
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from tripnest_common.logging import configure_logging

from app.core.config import get_settings
from app.db import database

logger = logging.getLogger("bookings.cli")


def migrate() -> None:
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")


def main() -> None:
    settings = get_settings()
    configure_logging(f"{settings.service_name}-cli", settings.log_level)
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument("command", choices=["migrate", "init", "reset"])
    args = parser.parse_args()

    migrate()  # bookings start empty: there is nothing to seed
    if args.command == "reset":
        with database.engine.begin() as conn:
            conn.execute(text("TRUNCATE passengers, booking_items, bookings"))
        logger.info("All bookings deleted")


if __name__ == "__main__":
    main()
