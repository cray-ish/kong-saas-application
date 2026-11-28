"""Operational commands: python -m app.cli {migrate,seed,init,reset}."""

import argparse
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from tripnest_common.logging import configure_logging

from app.core.config import get_settings
from app.db import database
from app.seed import loader

logger = logging.getLogger("flights.cli")


def migrate() -> None:
    command.upgrade(Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head")


def seed() -> None:
    settings = get_settings()
    loader.seed(database.engine, days=settings.seed_days, random_seed=settings.seed_random)


def main() -> None:
    settings = get_settings()
    configure_logging(f"{settings.service_name}-cli", settings.log_level)
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    parser.add_argument("command", choices=["migrate", "seed", "init", "reset"])
    args = parser.parse_args()

    if args.command == "migrate":
        migrate()
    elif args.command == "seed":
        seed()
    elif args.command == "init":  # idempotent: safe on every startup
        migrate()
        if loader.is_seeded(database.engine):
            logger.info("Data already present, skipping seed")
        else:
            seed()
    elif args.command == "reset":  # wipe and reload, for demo rehearsals
        migrate()
        loader.truncate(database.engine)
        seed()


if __name__ == "__main__":
    main()
