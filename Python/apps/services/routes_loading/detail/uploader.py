import json
from collections.abc import Iterable

import pandas as pd
from pandas import DataFrame
from services.routes_loading.detail.helpers import nan_to_none_mapper
from shared.exceptions.routes_loading import (
    CompanyNotFoundException,
    InvalidDroppRow,
    InvalidRouteTypeException,
    NoPriceInRouteException,
    PointNotFoundException,
)
from shared.models.upoader_fields_config import UploaderFieldsConfig
from shared.orm.company import CompanyModel
from shared.orm.container import ContainerModel, ContainerType
from shared.orm.drop import DropModel
from shared.orm.point import PointModel
from shared.orm.point_synonym import PointSynonymModel
from shared.orm.route import (
    ContainerOwner,
    ContainerShipmentTerms,
    ContainerTransferTerms,
    PriceModel,
    RouteModel,
    RouteType,
    ServicePriceModel,
)
from shared.orm.service import ServiceModel
from sqlalchemy import select
from sqlalchemy.orm import joinedload

# TODO: move all sqlalchemy operations to 'data'

ContainerRawType = dict[str, str | int | ContainerType]
ContainerUid = tuple[int, str, int, int]
ContainerStore = dict[ContainerUid, ContainerModel]

CompaniesStore = dict[str, CompanyModel]

ServicesStore = dict[str, ServiceModel]

PointsStore = list[PointModel]
PointsHashedStore = dict[str, PointModel]


async def load_companies(db_session, companies) -> CompaniesStore:
    models = {}
    existing_models = (await db_session.execute(select(CompanyModel))).scalars().all()

    for company in existing_models:
        models[company.name] = company

    for company in companies:
        if not models.get(company):
            models[company] = await db_session.merge(
                CompanyModel(name=company),
                load=True,
            )

    await db_session.commit()
    return models


async def load_points(db_session, df) -> PointsStore:
    models: list[PointModel | None] = [None] * len(df)
    existing_points = (await db_session.execute(select(PointModel))).scalars().all()
    existing_models_lower = {point.city.lower(): point for point in existing_points}

    for i, row in enumerate(df.itertuples()):
        arguments = row._asdict()
        del arguments["Index"]

        point = existing_models_lower.get(arguments["city"].lower())
        if not point:
            point = await db_session.merge(
                PointModel(**arguments),
                load=True,
            )
            existing_models_lower[point.city.lower()] = point

        models[i] = point

    await db_session.commit()
    return models  # type: ignore[return-value]


async def load_services(db_session, df: DataFrame, fc: UploaderFieldsConfig) -> ServicesStore:
    models = {}
    existing_models = (await db_session.execute(select(ServiceModel))).scalars().all()

    for service in existing_models:
        models[service.internal_name] = service

    for _, row in df.iterrows():
        internal_name = row[fc.column_name]

        if not models.get(internal_name):
            including = row[fc.including]
            if not including or pd.isna(including):
                mandatory = default = False
            elif including == 1:
                default = True
                mandatory = False
            else:
                mandatory = default = True

            models[internal_name] = await db_session.merge(
                ServiceModel(
                    name=row[fc.service_name],
                    internal_name=internal_name,
                    description=nan_to_none_mapper(row[fc.description]) or "",
                    mandatory=mandatory,
                    default=default,
                ),
                load=True,
            )

    await db_session.commit()
    return models


async def load_containers(db_session, containers: list[ContainerRawType]) -> ContainerStore:
    models = {}
    existing_models = (await db_session.execute(select(ContainerModel))).scalars().all()

    for container in existing_models:
        models[(
            container.size,
            container.type.value,
            container.weight_from,
            container.weight_to,
        )] = container

    for container in containers:
        container_complex_id = (
            container["size"],
            container["type"],
            container["weight_from"],
            container["weight_to"],
        )
        if not models.get(container_complex_id):
            container["type"] = ContainerType(container["type"])
            models[container_complex_id] = await db_session.merge(
                ContainerModel(**container),
                load=True,
            )

    await db_session.commit()
    return models


def _parse_vat_included(value) -> bool | None:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "да", "вкл"):
        return True
    if text in ("0", "false", "no", "нет", "выкл"):
        return False
    return None


def create_route_service(
    route: RouteModel,
    services: ServicesStore,
    container: ContainerModel | None,
    service_column_name: str,
    row,
    fc: UploaderFieldsConfig,
):
    price_column = getattr(fc, service_column_name)
    currency_column = getattr(fc, f"{service_column_name}_currency")

    internal_service_name = price_column.split("#")[0].strip()
    service = services.get(internal_service_name)
    if not service:
        return

    currency = nan_to_none_mapper(row[currency_column])
    price = nan_to_none_mapper(row[price_column])

    currency = str(currency).strip().upper() if currency else None
    price = float(price) if price not in (None, "") else None

    vat_column = getattr(fc, f"{service_column_name}_vat", "") or ""
    vat_value = nan_to_none_mapper(row[vat_column]) if vat_column and vat_column in row else None

    return ServicePriceModel(
        route=route,
        service=service,
        container=container,
        currency=currency,
        price=price,
        vat_included=_parse_vat_included(vat_value),
    )


def create_route_services(
    route: RouteModel,
    services: ServicesStore,
    containers: ContainerStore,
    row,
    fc: UploaderFieldsConfig,
):
    for service_column_name in fc.services:
        create_route_service(route, services, None, service_column_name, row, fc)

    for service_column_name, container_descriptor in fc.services_with_container.items():
        container = containers.get(container_descriptor)
        if container:
            create_route_service(route, services, container, service_column_name, row, fc)


def _optional_row_value(row, column_name: str):
    if not column_name or column_name not in row:
        return None
    return nan_to_none_mapper(row[column_name])


def _cell_currency(row, column_name: str, default: str) -> str:
    currency = _optional_row_value(row, column_name)
    return str(currency).strip().upper() if currency else default


def create_route(  # noqa: C901
    containers: ContainerStore,
    companies: CompaniesStore,
    points: PointsHashedStore,
    services: ServicesStore,
    row,
    fc: UploaderFieldsConfig,
    route_type: RouteType,
):
    # Container terms
    ctt = ContainerTransferTerms(row[fc.container_transfer_terms].upper())
    cst = ContainerShipmentTerms(row[fc.container_shipment_terms].upper())
    co = ContainerOwner(row[fc.container_condition].upper())

    sea_prices = None, None, None
    rail_prices = None, None, None, None
    truck_prices = None, None, None

    if route_type is RouteType.SEA:
        sea_prices = tuple(map(nan_to_none_mapper, (
            row[fc.sea_20dc],
            _optional_row_value(row, fc.sea_40dc),
            row[fc.sea_40hc],
        )))

        if all(price is None for price in sea_prices):
            raise NoPriceInRouteException

    elif route_type is RouteType.RAIL:
        rail_prices = tuple(map(nan_to_none_mapper, (
            row[fc.rail_20dc24t],
            row[fc.rail_20dc28t],
            _optional_row_value(row, fc.rail_40dc),
            row[fc.rail_40hc],
        )))

        if all(price is None for price in rail_prices):
            raise NoPriceInRouteException

    elif route_type is RouteType.TRUCK:
        truck_prices = tuple(map(nan_to_none_mapper, (
            row[fc.truck_20dc],
            _optional_row_value(row, fc.truck_40dc),
            row[fc.truck_40hc],
        )))

        if all(price is None for price in truck_prices):
            raise NoPriceInRouteException

    else:
        raise InvalidRouteTypeException(route_type)

    company_name = row[fc.company]
    if company_name not in companies:
        raise PointNotFoundException(row[fc.company])
    company = companies[company_name]

    try:
        start_point = points[row[fc.start_point].lower()]
        end_point = points[row[fc.end_point].lower()]
        dropp_off_point = (
            None if pd.isna(row[fc.dropp_off_point])
            else points.get(row[fc.dropp_off_point].lower())
        )
    except KeyError as e:
        raise PointNotFoundException(e.args[0]) from e

    effective_from = row[fc.effective_from]
    effective_to = row[fc.effective_to]

    is_through = bool(row[fc.is_through])

    route = RouteModel(
        type=RouteType(route_type),
        company=company,
        start_point=start_point,
        end_point=end_point,
        dropp_off_point=dropp_off_point,
        effective_from=effective_from,
        effective_to=effective_to,
        comment=nan_to_none_mapper(row[fc.comment]),
        timetable=nan_to_none_mapper(row[fc.timetable]),
        container_transfer_terms=ctt,
        container_shipment_terms=cst,
        container_owner=co,
        is_through=is_through,
    )

    conversation = nan_to_none_mapper(row[fc.conversation_percents])

    if route.type is RouteType.SEA:
        dc20_24t = sea_prices[0]
        dc20_24t_currency = _cell_currency(row, fc.sea_20dc_currency, "USD")
        dc20_28t = dc20_24t
        dc20_28t_currency = dc20_24t_currency
        dc40 = sea_prices[1]
        dc40_currency = _cell_currency(row, fc.sea_40dc_currency, "USD")
        hc40 = sea_prices[2]
        hc40_currency = _cell_currency(row, fc.sea_40hc_currency, "USD")
    elif route.type is RouteType.RAIL:
        dc20_24t = rail_prices[0]
        dc20_24t_currency = _cell_currency(row, fc.rail_20dc24t_currency, "РУБ")
        dc20_28t = rail_prices[1]
        dc20_28t_currency = _cell_currency(row, fc.rail_20dc28t_currency, "РУБ")
        dc40 = rail_prices[2]
        dc40_currency = _cell_currency(row, fc.rail_40dc_currency, "РУБ")
        hc40 = rail_prices[3]
        hc40_currency = _cell_currency(row, fc.rail_40hc_currency, "РУБ")
    elif route.type is RouteType.TRUCK:
        dc20_24t = truck_prices[0]
        dc20_24t_currency = _cell_currency(row, fc.truck_20dc_currency, "РУБ")
        dc20_28t = None
        dc20_28t_currency = "РУБ"
        dc40 = truck_prices[1]
        dc40_currency = _cell_currency(row, fc.truck_40dc_currency, "РУБ")
        hc40 = truck_prices[2]
        hc40_currency = _cell_currency(row, fc.truck_40hc_currency, "РУБ")
    else:
        raise InvalidRouteTypeException(route_type)

    if dc20_24t is not None:
        PriceModel(
            container=containers[(20, "DC", 0, 24)],
            route=route,
            currency=dc20_24t_currency,
            value=dc20_24t,
            conversation_percents=conversation,
        )
    if dc20_28t is not None:
        PriceModel(
            container=containers[(20, "DC", 24, 28)],
            route=route,
            currency=dc20_28t_currency,
            value=dc20_28t,
            conversation_percents=conversation,
        )
    if dc40 is not None:
        PriceModel(
            container=containers[(40, "DC", 0, 28)],
            route=route,
            currency=dc40_currency,
            value=dc40,
            conversation_percents=conversation,
        )
    if hc40 is not None:
        PriceModel(
            container=containers[(40, "HC", 0, 28)],
            route=route,
            currency=hc40_currency,
            value=hc40,
            conversation_percents=conversation,
        )

    create_route_services(route, services, containers, row, fc)

    return route


def create_dropp(
    containers: ContainerStore,
    companies: CompaniesStore,
    points: PointsHashedStore,
    row,
    fc: UploaderFieldsConfig,
):
    company_name = row[fc.company]
    if not company_name:
        raise InvalidDroppRow

    company_name = company_name.upper()
    if company_name not in companies:
        raise CompanyNotFoundException(row[fc.company])

    company = companies[company_name]

    try:
        start_point = points[(row[fc.start_point] or "").lower()]
        end_point = points[(row[fc.end_point] or "").lower()]
    except KeyError as e:
        raise PointNotFoundException(e.args[0]) from e

    effective_from = row[fc.effective_from]
    effective_to = row[fc.effective_to]

    if not effective_from or not effective_to:
        raise InvalidDroppRow

    currency = "USD"
    price_20dc = row[fc.drop20]
    price_40hc = row[fc.drop40]
    conversation_percents = row[fc.conversation_percents]

    base_config = {
        "start_point": start_point,
        "end_point": end_point,
        "company": company,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "conversation_percents": conversation_percents,
        "currency": currency,
    }

    all_dropp: list[DropModel] = []
    if price_20dc is not None and not pd.isna(price_20dc):
        all_dropp.extend((
            DropModel(**base_config, price=price_20dc, container=containers[(20, "DC", 0, 24)]),
            DropModel(**base_config, price=price_20dc, container=containers[(20, "DC", 24, 28)]),
        ))
    if price_40hc is not None and not pd.isna(price_40hc):
        all_dropp.append(DropModel(**base_config, price=price_40hc, container=containers[(40, "HC", 0, 28)]))

    return all_dropp


async def load_routes(db_session, routes):
    existing_routes = (await db_session.execute(select(RouteModel).options(
        joinedload(RouteModel.start_point),
        joinedload(RouteModel.end_point),
        joinedload(RouteModel.company),
    ))).scalars().all()

    existing_routes_set = {(
        route.company.name,
        route.start_point.city,
        route.end_point.city,
        route.dropp_off_point.city if route.dropp_off_point else None,
        route.effective_from if isinstance(route.effective_from, str) else route.effective_from.date().isoformat(),
        route.effective_to if isinstance(route.effective_to, str) else route.effective_to.date().isoformat(),
        route.container_shipment_terms,
        route.container_transfer_terms,
        route.container_owner,
        route.is_through,
    ) for route in existing_routes}

    for route in routes:
        route_key = (
            route.company.name,
            route.start_point.city,
            route.end_point.city,
            route.dropp_off_point.city if route.dropp_off_point else None,
            route.effective_from if isinstance(route.effective_from, str) else route.effective_from.date().isoformat(),
            route.effective_to if isinstance(route.effective_to, str) else route.effective_to.date().isoformat(),
            route.container_shipment_terms,
            route.container_transfer_terms,
            route.container_owner,
            route.is_through,
        )
        if route_key in existing_routes_set:
            continue

        await db_session.merge(route)
        existing_routes_set.add(route_key)

    await db_session.commit()


async def load_dropp(db_session, dropp: list[Iterable[DropModel]]):
    existing_dropp = (await db_session.execute(select(DropModel).options(
        joinedload(DropModel.start_point),
        joinedload(DropModel.end_point),
        joinedload(DropModel.company),
        joinedload(DropModel.container),
    ))).scalars().all()

    existing_dropp_set = {(
        item.start_point.city,
        item.end_point.city,
        item.company.name,
        (item.container.size, item.container.type, item.container.weight_from, item.container.weight_to),
        item.effective_from if isinstance(item.effective_from, str) else item.effective_from.date().isoformat(),
        item.effective_to if isinstance(item.effective_to, str) else item.effective_to.date().isoformat(),
    ) for item in existing_dropp}

    for items_group in dropp:
        for item in items_group:
            dropp_key = (
                item.start_point.city,
                item.end_point.city,
                item.company.name,
                (item.container.size, item.container.type, item.container.weight_from, item.container.weight_to),
                item.effective_from if isinstance(item.effective_from, str) else item.effective_from.date().isoformat(),
                item.effective_to if isinstance(item.effective_to, str) else item.effective_to.date().isoformat(),
            )
            if dropp_key in existing_dropp_set:
                continue

            await db_session.merge(item)
            existing_dropp_set.add(dropp_key)

    await db_session.commit()


async def load_synonyms(db_session, rules_by_mode):
    existing_synonyms = {
        (row.apply_mode, row.lang, row.origin): row
        for row in (await db_session.execute(select(PointSynonymModel))).scalars().all()
    }

    for mode, rules in rules_by_mode.items():
        for _index, lang, origin, variants, _mode in rules:
            synonym_key = (mode, lang, origin)
            row = existing_synonyms.get(synonym_key)
            if row is None:
                row = await db_session.merge(
                    PointSynonymModel(
                        lang=lang,
                        origin=origin,
                        synonyms=json.dumps(variants, ensure_ascii=False),
                        apply_mode=mode,
                    ),
                    load=True,
                )
                existing_synonyms[synonym_key] = row
                continue

            merged: list[str] = []
            seen: set[str] = set()
            for synonym in [*json.loads(row.synonyms), *variants]:
                if synonym and synonym.casefold() != origin.casefold() and synonym not in seen:
                    seen.add(synonym)
                    merged.append(synonym)
            row.synonyms = json.dumps(merged, ensure_ascii=False)

    await db_session.commit()
