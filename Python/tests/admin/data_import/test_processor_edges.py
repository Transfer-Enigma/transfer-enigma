import pandas as pd
import pytest
from services.routes_loading.detail.uploader import (
    create_route,
    load_dropp,
    load_points,
    load_routes,
    load_services,
)
from services.routes_loading.processor import (
    _routes_of_type,
    process_conversion_percents,
    process_points_services_effectivity,
    process_routes_df,
)
from shared.exceptions.routes_loading import InvalidRouteConditionException
from shared.models.upoader_fields_config import DEFAULT_UPLOADER_FIELDS_CONFIG, UploaderFieldsConfig
from shared.orm.container import ContainerType
from shared.orm.drop import DropModel
from shared.orm.route import PriceModel, RouteType, ServicePriceModel
from sqlalchemy import select

from ...factories import (
    CompanyFactory,
    ContainerFactory,
    DropFactory,
    PointFactory,
    PriceFactory,
    RouteFactory,
    ServiceFactory,
    ServicePriceFactory,
)

FC = UploaderFieldsConfig.model_validate(DEFAULT_UPLOADER_FIELDS_CONFIG)


def test_empty_terminal_and_dropp_columns_do_not_crash() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.terminal: [float("nan")],
        FC.dropp_off_point: [float("nan")],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
    })
    warnings: list = []
    out = process_points_services_effectivity(df, warnings, FC, "SEA")
    assert len(out) == 1
    assert warnings == []


def test_conversion_percents_fills_missing_with_zero() -> None:
    df = pd.DataFrame({FC.conversation_percents: [float("nan"), "7%", 5]})
    out = process_conversion_percents(df, FC)
    assert out[FC.conversation_percents].iloc[0] == 0
    assert float(out[FC.conversation_percents].iloc[1]) == 7.0
    assert out[FC.conversation_percents].iloc[2] == 5


def test_routes_of_type_missing_slice_is_empty() -> None:
    df = pd.DataFrame({"x": [1]})
    df.index = pd.MultiIndex.from_tuples([(RouteType.SEA, 0)], names=[FC.route_type, "Index"])
    assert len(_routes_of_type(df, RouteType.SEA)) == 1
    assert len(_routes_of_type(df, RouteType.RAIL)) == 0


def test_process_routes_df_warns_on_invalid_price_cells() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
        FC.sea_20dc: ["1,500"],
        FC.sea_40hc: [2000.0],
        FC.exp: ["abc"],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert len(out) == 1
    assert ("InvalidCellValues", ((0, FC.sea_20dc), (0, FC.exp)), "SEA") in warnings


def test_process_conversion_percents_warns_and_zeroes_garbage() -> None:
    df = pd.DataFrame({FC.conversation_percents: ["abc", "7%", None]})
    warnings: list = []
    out = process_conversion_percents(df, FC, warnings, "SEA")
    assert out[FC.conversation_percents].tolist() == [0, 7.0, 0]
    assert warnings == [("InvalidCellValues", ((0, FC.conversation_percents),), "SEA")]


def test_process_routes_df_normalizes_is_through() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"] * 3,
        FC.end_point: ["Beta"] * 3,
        FC.company: ["CO"] * 3,
        FC.effective_from: ["2030-01-01"] * 3,
        FC.effective_to: ["2030-12-31"] * 3,
        FC.sea_20dc: [1000.0] * 3,
        FC.sea_40hc: [None] * 3,
        FC.is_through: ["0", "1", "abc"],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert out[FC.is_through].tolist() == [False, True, True]
    assert ("InvalidCellValues", ((2, FC.is_through),), "SEA") in warnings


def test_process_routes_df_warns_on_invalid_currency() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
        FC.sea_20dc: [1000.0],
        FC.sea_40hc: [None],
        FC.sea_20dc_currency: ["123"],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert len(out) == 1
    assert ("InvalidCellValues", ((0, FC.sea_20dc_currency),), "SEA") in warnings


def test_process_routes_df_warns_on_inverted_period() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.company: ["CO"],
        FC.effective_from: ["2030-12-31"],
        FC.effective_to: ["2030-01-01"],
        FC.sea_20dc: [1000.0],
        FC.sea_40hc: [None],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert len(out) == 1
    assert ("InvalidEffectivePeriod", (0,), "SEA") in warnings


def test_create_route_invalid_condition_names_value() -> None:
    row = pd.Series({
        FC.container_transfer_terms: "ZZZ",
        FC.container_shipment_terms: "FOR",
        FC.container_condition: "COC",
    })
    with pytest.raises(InvalidRouteConditionException) as exc_info:
        create_route({}, {}, {}, {}, row, FC, RouteType.SEA)
    assert exc_info.value.condition == "ZZZ"


def test_process_routes_df_missing_company_column_drops_rows() -> None:
    df = pd.DataFrame({
        FC.start_point: ["Alpha"],
        FC.end_point: ["Beta"],
        FC.effective_from: ["2030-01-01"],
        FC.effective_to: ["2030-12-31"],
        FC.sea_20dc: [1000.0],
        FC.sea_40hc: [None],
    })
    warnings: list = []
    out = process_routes_df(df, RouteType.SEA, warnings, FC)
    assert out.empty
    assert any(warning[0] == "MissingRoutesDataException" for warning in warnings)


async def test_load_routes_updates_existing_route_prices_and_services(sqlite_session) -> None:
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta", RU_city="Бета")
    container = ContainerFactory()
    service = ServiceFactory()
    existing = RouteFactory(company=company, start_point=start_point, end_point=end_point, comment="old")
    existing_price = PriceFactory(route=existing, container=container, value=100.0, currency="USD")
    existing_service = ServicePriceFactory(route=existing, service=service, container=container, price=10.0)
    sqlite_session.add_all([
        company, start_point, end_point, container, service, existing, existing_price, existing_service,
    ])
    await sqlite_session.commit()

    incoming = RouteFactory(company=company, start_point=start_point, end_point=end_point, comment="new")
    PriceFactory(route=incoming, container=container, value=250.0, currency="EUR", conversation_percents=5)
    ServicePriceFactory(route=incoming, service=service, container=container, price=42.0, currency="EUR")

    inserted, updated = await load_routes(sqlite_session, [incoming])

    assert (inserted, updated) == (0, 1)
    prices = (await sqlite_session.execute(select(PriceModel))).scalars().all()
    assert len(prices) == 1
    assert prices[0].value == 250.0
    assert prices[0].currency == "EUR"
    assert prices[0].conversation_percents == 5
    service_prices = (await sqlite_session.execute(select(ServicePriceModel))).scalars().all()
    assert len(service_prices) == 1
    assert service_prices[0].price == 42.0
    assert existing.comment == "new"


async def test_load_routes_replaces_price_set(sqlite_session) -> None:
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta", RU_city="Бета")
    container20 = ContainerFactory()
    container40 = ContainerFactory(size=40, weight_from=0, weight_to=28, name="40HC", type=ContainerType.HC)
    existing = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    price20 = PriceFactory(route=existing, container=container20, value=100.0)
    price40 = PriceFactory(route=existing, container=container40, value=200.0)
    sqlite_session.add_all([company, start_point, end_point, container20, container40, existing, price20, price40])
    await sqlite_session.commit()

    incoming = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    PriceFactory(route=incoming, container=container20, value=300.0)

    await load_routes(sqlite_session, [incoming])

    prices = (await sqlite_session.execute(select(PriceModel))).scalars().all()
    assert len(prices) == 1
    assert prices[0].container_id == container20.id
    assert prices[0].value == 300.0


async def test_load_routes_inserts_new_container_price_for_existing_route(sqlite_session) -> None:
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta", RU_city="Бета")
    container20 = ContainerFactory()
    container40 = ContainerFactory(size=40, weight_from=0, weight_to=28, name="40HC", type=ContainerType.HC)
    existing = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    price20 = PriceFactory(route=existing, container=container20, value=100.0)
    sqlite_session.add_all([company, start_point, end_point, container20, container40, existing, price20])
    await sqlite_session.commit()

    incoming = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    PriceFactory(route=incoming, container=container40, value=400.0)

    await load_routes(sqlite_session, [incoming])

    prices = (await sqlite_session.execute(select(PriceModel))).scalars().all()
    assert len(prices) == 1
    assert prices[0].container_id == container40.id
    assert prices[0].value == 400.0


async def test_load_routes_duplicate_rows_in_one_run_last_wins(sqlite_session) -> None:
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta", RU_city="Бета")
    container = ContainerFactory()
    sqlite_session.add_all([company, start_point, end_point, container])
    await sqlite_session.commit()

    first = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    PriceFactory(route=first, container=container, value=100.0)
    second = RouteFactory(company=company, start_point=start_point, end_point=end_point)
    PriceFactory(route=second, container=container, value=200.0)

    inserted, updated = await load_routes(sqlite_session, [first, second])

    assert (inserted, updated) == (1, 1)
    prices = (await sqlite_session.execute(select(PriceModel))).scalars().all()
    assert len(prices) == 1
    assert prices[0].value == 200.0


async def test_load_dropp_updates_existing_price(sqlite_session) -> None:
    company = CompanyFactory()
    start_point = PointFactory(city="Alpha")
    end_point = PointFactory(city="Beta", RU_city="Бета")
    container = ContainerFactory()
    existing = DropFactory(
        container=container, company=company, start_point=start_point, end_point=end_point,
        price=500.0, conversation_percents=0,
    )
    sqlite_session.add_all([company, start_point, end_point, container, existing])
    await sqlite_session.commit()

    incoming = DropFactory(
        container=container, company=company, start_point=start_point, end_point=end_point,
        price=750.0, conversation_percents=3,
    )
    await load_dropp(sqlite_session, [[incoming]])

    drops = (await sqlite_session.execute(select(DropModel))).scalars().all()
    assert len(drops) == 1
    assert drops[0].price == 750.0
    assert drops[0].conversation_percents == 3


async def test_load_points_updates_existing_point(sqlite_session) -> None:
    existing = PointFactory(city="Alpha", country="Oldland", RU_city="Альфа", RU_country="Старая")
    sqlite_session.add(existing)
    await sqlite_session.commit()

    df = pd.DataFrame([{
        "city": "Alpha",
        "country": "Newland",
        "RU_city": "Альфа",
        "RU_country": "Новая",
    }])
    await load_points(sqlite_session, df)

    await sqlite_session.refresh(existing)
    assert existing.country == "Newland"
    assert existing.RU_country == "Новая"


async def test_load_services_updates_existing_service(sqlite_session) -> None:
    existing = ServiceFactory(
        internal_name="svc", name="Old", description="old", mandatory=False, default=False,
    )
    sqlite_session.add(existing)
    await sqlite_session.commit()

    df = pd.DataFrame([{
        FC.column_name: "svc",
        FC.service_name: "New",
        FC.description: "new",
        FC.including: 2,
    }])
    await load_services(sqlite_session, df, FC)

    await sqlite_session.refresh(existing)
    assert existing.name == "New"
    assert existing.description == "new"
    assert existing.mandatory is True
    assert existing.default is True
