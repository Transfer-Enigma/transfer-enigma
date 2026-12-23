from pydantic import BaseModel
from shared.models.errors import RouteError
from shared.models.route_entities import NormalizedRoutes


class RoutesDataResponse(BaseModel):
    errors: list[RouteError]
    routes: NormalizedRoutes
