from services.points.group import (
    _extend_grouped_point_with_port,
    _extract_port_from_name,
    group_companies,
    group_transfers,
)
from shared.models.group_points import (
    Company,
    GroupedPoint,
    GroupedPointWithPort,
    RawPoint,
    Translation,
)


def test_group_transfers_strips_the_excluded_branch_key():
    internal = GroupedPoint(
        ids={1},
        companies=[Company(id=7, name="Co")],
        translates={"ru": Translation(name="Ningbo", country="Китай")},
    )
    fesco = GroupedPoint(
        external_ids={"9001"},
        companies=[Company(id="FESCO", name="FESCO")],
        translates={"ru": Translation(name=" Ningbo ", country="Китай")},
    )

    result = group_transfers([internal, fesco], excluded_company_ids={"FESCO"})

    # The padded excluded name lands in the plain branch's entry, not a second one.
    assert len(result) == 1
    assert result[0].ids == {1}
    assert result[0].external_ids == {"9001"}


def test_extract_port_from_name_pins_the_trailing_definition():
    assert _extract_port_from_name("Name (Port)") == ("Name", "Port")
    assert _extract_port_from_name("Foo (Bar) Baz (Port)") == ("Foo (Bar) Baz", "Port")
    assert _extract_port_from_name("Name") == ("Name", None)
    # An empty pair of brackets is now an (empty) trailing suffix, so the
    # grouping key is the plain name; callers treat "" as no port.
    assert _extract_port_from_name("Name ()") == ("Name", "")
    # Surrounding whitespace is normalized away in both branches.
    assert _extract_port_from_name("Name ") == ("Name", None)
    assert _extract_port_from_name("  Name (Port) ") == ("Name", "Port")


def test_extend_grouped_point_unions_ids_and_deduplicates_companies():
    base = GroupedPointWithPort(
        ids={1},
        external_ids={"9001"},
        companies=[Company(id=7, name="Co")],
    )
    point = GroupedPoint(
        ids={2},
        external_ids={"9002"},
        companies=[Company(id=7, name="Co"), Company(id=8, name="Other")],
    )

    _extend_grouped_point_with_port(base, point)

    assert base.ids == {1, 2}
    assert base.external_ids == {"9001", "9002"}
    # The shared company (id 7) comes from both groups but is listed once.
    assert [company.id for company in base.companies] == [7, 8]


def test_group_companies_lists_a_shared_company_once():
    company = Company(id="FESCO", name="FESCO")
    translates = {"ru": Translation(name="Нингбо", country="Китай"), "en": Translation(name="Ningbo", country="China")}
    points = [
        RawPoint(id=9001, company=company, translates=translates),
        RawPoint(id=9002, company=company, translates=translates),
    ]

    grouped = group_companies(points, external_companies={"FESCO"})

    assert len(grouped) == 1
    # Two FESCO ids share the RU name, but the company is listed once.
    assert [item.id for item in grouped[0].companies] == ["FESCO"]
    assert grouped[0].external_ids == {"9001", "9002"}
