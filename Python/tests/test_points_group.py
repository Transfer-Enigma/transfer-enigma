from services.points.group import group_transfers
from shared.models.group_points import Company, GroupedPoint, Translation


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

    assert len(result) == 1
    assert result[0].ids == {1}
    assert result[0].external_ids == {"9001"}
