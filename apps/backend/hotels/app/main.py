from tripnest_common.app_factory import create_service_app

from app.api.routes import internal, public
from app.core.config import get_settings
from app.db import database

app = create_service_app(
    settings=get_settings(),
    title="TripNest Hotels API",
    description="Search hotels by city and stay dates, with live room availability. Prices are in USD.",
    routers=[public.router, internal.router],
    health_checks={"database": database.ping},
    database=database,
    openapi_tags=[{"name": "hotels", "description": "Hotel search, details and availability"}],
)
