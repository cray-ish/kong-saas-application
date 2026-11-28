from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session
from tripnest_common.database import Database

from app.core.config import get_settings

_settings = get_settings()
database = Database(_settings.database_url, _settings.db_pool_size)


def get_session() -> Iterator[Session]:
    yield from database.session()


SessionDep = Annotated[Session, Depends(get_session)]
