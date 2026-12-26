import datetime
import logging

import aiohttp
from shared.config import get_settings
from shared.models.container_designation import parse_container_designation
from shared.models.route_entities import ContainerItem

from ..cache import containers_parts, get_containers_backend
from .transformers.containers import transform_containers

logger = logging.getLogger(__name__)


async def get_containers(date: datetime.date, departure_id: str, destination_id: str):
    backend = get_containers_backend(date)
    parts = containers_parts(date, departure_id, destination_id)

    cached_data = await backend.get(*parts, model=ContainerItem)
    if cached_data:
        return cached_data

    containers = await _fetch_containers(date, departure_id, destination_id)
    backend.silent_set_async(*parts, data=containers, dump=True)
    return containers


async def _fetch_containers(date: datetime.date, departure_id: str, destination_id: str):
    async with aiohttp.ClientSession() as session:
        resp = await session.get(
            "https://my.fesco.com/api/v2/lk/offers/fit/wte?date={}&from={}&to={}".format(
                date.isoformat(),
                departure_id,
                destination_id,
            ),
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {get_settings().FESCO_API_KEY}",
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36",
                "X-Lk-Lang": "RU",
            },
        )
        resp.raise_for_status()
        data_to = await resp.json()

    return transform_containers(data_to.get("data"))


def _container_type(container) -> str:
    value = getattr(container.type, "value", container.type)
    return str(value).strip().upper()


def search_container_ids(containers: list, weight: int, container_type: str):
    size, requested_type = parse_container_designation(container_type)
    candidates = [
        container
        for container in containers
        if container.size == size
        and (not container.weight_to or container.weight_from <= weight <= container.weight_to)
    ]

    # 40DC searches both pools; duplicate offers are collapsed later in prefer_requested_container_prices.
    allowed_types = {requested_type, "HC"} if (size, requested_type) == (40, "DC") else {requested_type}
    pool = [c for c in candidates if _container_type(c) in allowed_types]
    return [c.id for c in pool]
