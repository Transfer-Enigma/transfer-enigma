import pytest
from pandas import DataFrame
from services.routes_loading.detail.uploader import ContainerRawType, load_containers
from services.routes_loading.errors_parser import parse_warning
from services.routes_loading.processor import (
    derive_required_containers,
    load_import_containers,
    parse_containers_sheet,
)
from shared.models.upoader_fields_config import DEFAULT_UPLOADER_FIELDS_CONFIG, UploaderFieldsConfig
from shared.orm.container import ContainerModel
from shared.orm.route import PriceModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

COLUMNS = ["size", "type", "weight_from", "weight_to", "name"]
FC = UploaderFieldsConfig.model_validate(DEFAULT_UPLOADER_FIELDS_CONFIG)

STANDARD_40DC: ContainerRawType = {"size": 40, "weight_from": 0, "weight_to": 28, "type": "DC", "name": "40DC≤28t"}


def _sheet(rows: list[list]) -> DataFrame:
    return DataFrame(rows, columns=COLUMNS)


def test_parse_valid_rows_normalizes_cells():
    containers, invalid = parse_containers_sheet(
        _sheet(
            [
                [20, " dc ", 0, 24, " 20DC≤24t "],
                ["40", "hc", "0", "28.0", "40HC≤28t"],
                [20.0, "DC", 24, 28, "20DC 24-28t"],
                [20, " hc ", 28, 32, "20HC 28-32t"],
                [45, "rf", 0, 30, "45RF≤30t"],
            ]
        )
    )

    assert invalid == []
    assert containers == [
        {"size": 20, "type": "DC", "weight_from": 0, "weight_to": 24, "name": "20DC≤24t"},
        {"size": 40, "type": "HC", "weight_from": 0, "weight_to": 28, "name": "40HC≤28t"},
        {"size": 20, "type": "DC", "weight_from": 24, "weight_to": 28, "name": "20DC 24-28t"},
        {"size": 20, "type": "HC", "weight_from": 28, "weight_to": 32, "name": "20HC 28-32t"},
        {"size": 45, "type": "RF", "weight_from": 0, "weight_to": 30, "name": "45RF≤30t"},
    ]


def test_parse_skips_blank_rows():
    containers, invalid = parse_containers_sheet(
        _sheet(
            [
                [None, None, None, None, None],
                [40, "DC", 0, 28, "40DC≤28t"],
                ["", " ", "", "", ""],
            ]
        )
    )

    assert invalid == []
    assert containers == [
        {"size": 40, "type": "DC", "weight_from": 0, "weight_to": 28, "name": "40DC≤28t"}
    ]


def test_parse_rejects_invalid_rows():
    containers, invalid = parse_containers_sheet(
        _sheet(
            [
                [0, "DC", 0, 24, "20DC"],
                [-20, "DC", 0, 24, "20DC"],
                [20.5, "DC", 0, 24, "20DC"],
                ["abc", "DC", 0, 24, "20DC"],
                [20, "X-X", 0, 24, "20DC"],
                [20, "DC", "abc", 24, "20DC"],
                [20, "DC", 28, 24, "20DC"],
                [20, "DC", 0, 24, ""],
                [20, "DC", 0, 24, "x" * 31],
            ]
        )
    )

    assert containers == []
    assert invalid == list(range(9))


def test_parse_duplicate_uid_first_row_wins():
    containers, invalid = parse_containers_sheet(
        _sheet(
            [
                [40, "DC", 0, 28, "First"],
                [40, "dc", 0.0, 28, "Second"],
                [40, "HC", 0, 28, "40HC≤28t"],
            ]
        )
    )

    assert invalid == [1]
    assert containers == [
        {"size": 40, "type": "DC", "weight_from": 0, "weight_to": 28, "name": "First"},
        {"size": 40, "type": "HC", "weight_from": 0, "weight_to": 28, "name": "40HC≤28t"},
    ]


def test_parse_missing_header_makes_rows_invalid():
    df = DataFrame([[20, "DC", 0, 24]], columns=["size", "type", "weight_from", "weight_to"])

    containers, invalid = parse_containers_sheet(df)

    assert containers == []
    assert invalid == [0]


def test_parse_accepts_name_of_max_length():
    containers, invalid = parse_containers_sheet(_sheet([[20, "DC", 0, 24, "x" * 30]]))

    assert invalid == []
    assert containers[0]["name"] == "x" * 30


@pytest.mark.asyncio
async def test_load_containers_sheet_name_wins_over_standard(sqlite_session: AsyncSession):
    sheet_containers, invalid = parse_containers_sheet(
        _sheet(
            [
                [40, "DC", 0, 28, "Sheet 40DC"],
                [20, "DC", 28, 32, "Custom 20DC"],
            ]
        )
    )
    assert invalid == []

    await load_containers(sqlite_session, [dict(STANDARD_40DC), *sheet_containers])

    stored = (await sqlite_session.execute(select(ContainerModel))).scalars().all()
    by_uid = {(c.size, c.type, c.weight_from, c.weight_to): c for c in stored}
    renamed = by_uid[(40, "DC", 0, 28)]
    assert renamed.name == "Sheet 40DC"
    custom = by_uid[(20, "DC", 28, 32)]
    assert custom.name == "Custom 20DC"
    assert len(stored) == 2


@pytest.mark.asyncio
async def test_load_containers_never_deletes_absent_containers(sqlite_session: AsyncSession):
    sqlite_session.add(
        ContainerModel(size=45, weight_from=0, weight_to=30, name="Kept", type="HC")
    )
    await sqlite_session.flush()

    await load_containers(sqlite_session, [dict(STANDARD_40DC)])

    names = (await sqlite_session.execute(select(ContainerModel.name))).scalars().all()
    assert "Kept" in names
    assert "40DC≤28t" in names


def test_derive_required_containers_from_mapping_covers_standard_four():
    derived = derive_required_containers(FC)

    assert {(c["size"], c["type"], c["weight_from"], c["weight_to"]): c["name"] for c in derived} == {
        (20, "DC", 0, 24): "20DC≤24t",
        (20, "DC", 24, 28): "20DC 24-28t",
        (40, "DC", 0, 28): "40DC≤28t",
        (40, "HC", 0, 28): "40HC≤28t",
    }


@pytest.mark.asyncio
async def test_sheet_name_wins_over_derived_for_same_uid(sqlite_session: AsyncSession):
    sheet_containers, invalid = parse_containers_sheet(_sheet([[40, "HC", 0, 28, "Sheet 40HC"]]))
    assert invalid == []

    containers = await load_import_containers(sqlite_session, FC, sheet_containers)

    stored = (await sqlite_session.execute(select(ContainerModel))).scalars().all()
    by_uid = {(c.size, c.type, c.weight_from, c.weight_to): c for c in stored}
    assert by_uid[(40, "HC", 0, 28)].name == "Sheet 40HC"
    assert containers[(40, "HC", 0.0, 28.0)].name == "Sheet 40HC"
    assert by_uid[(20, "DC", 0, 24)].name == "20DC≤24t"
    assert by_uid[(20, "DC", 24, 28)].name == "20DC 24-28t"
    assert by_uid[(40, "DC", 0, 28)].name == "40DC≤28t"
    assert len(stored) == 4


@pytest.mark.asyncio
async def test_derived_and_sheet_containers_load_without_prices(sqlite_session: AsyncSession):
    sheet_containers, invalid = parse_containers_sheet(_sheet([[20, "HC", 28, 32, "Xlsx Custom 20HC"]]))
    assert invalid == []

    await load_import_containers(sqlite_session, FC, sheet_containers)

    stored = (await sqlite_session.execute(select(ContainerModel))).scalars().all()
    by_uid = {(c.size, c.type, c.weight_from, c.weight_to): c for c in stored}
    assert by_uid[(20, "HC", 28, 32)].name == "Xlsx Custom 20HC"
    assert by_uid[(20, "DC", 0, 24)].name == "20DC≤24t"
    assert by_uid[(20, "DC", 24, 28)].name == "20DC 24-28t"
    assert by_uid[(40, "DC", 0, 28)].name == "40DC≤28t"
    assert by_uid[(40, "HC", 0, 28)].name == "40HC≤28t"
    assert len(stored) == 5
    prices = (await sqlite_session.execute(select(PriceModel))).scalars().all()
    assert prices == []


def test_invalid_container_row_warning_renders_sheet_row_numbers():
    rendered = parse_warning("InvalidContainerRow", (0, 2), "Контейнеры", FC)

    assert rendered["row_numbers"] == [2, 4]
    assert "Контейнеры" in rendered["error"]
