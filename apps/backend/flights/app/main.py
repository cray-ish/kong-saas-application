from tripnest_common.app_factory import create_service_app

from app.api.routes import internal, public
from app.core.config import get_settings
from app.db import database

app = create_service_app(
    settings=get_settings(),
    title="TripNest Flights API",
    description="Search flights between real airports and look up flight details. Prices are in USD, per passenger.",
    routers=[public.router, internal.router],
    health_checks={"database": database.ping},
    database=database,
    openapi_tags=[
        {"name": "flights", "description": "Flight search and details"},
        {"name": "airports", "description": "Airport lookup"},
    ],
)
