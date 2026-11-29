from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker


class Database:
    """Owns the engine and session factory for one service database."""

    def __init__(self, url: str, pool_size: int = 5) -> None:
        options: dict[str, object] = {"pool_pre_ping": True}
        if not url.startswith("sqlite"):
            options |= {
                "pool_size": pool_size,
                "max_overflow": pool_size,
                # Always talk UTC with the DB, whatever the server's local time zone is.
                "connect_args": {"options": "-c timezone=UTC"},
            }
        self.engine = create_engine(url, **options)
        self.session_factory = sessionmaker(self.engine, expire_on_commit=False)

    def session(self) -> Iterator[Session]:
        """FastAPI dependency: one session per request, always closed."""
        session = self.session_factory()
        try:
            yield session
        finally:
            session.close()

    def ping(self) -> None:
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
