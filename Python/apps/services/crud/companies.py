from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.companies import CompanyCreate, CompanyPatch
from shared.orm.company import CompanyModel


class CRUDCompany(CRUDBase[CompanyModel, CompanyCreate, CompanyPatch]):
    model = CompanyModel
    create_schema = CompanyCreate
    patch_schema = CompanyPatch
    list_filters = (FilterDef("q", (CompanyModel.name,), "like", description="Search by name"),)


crud_companies = CRUDCompany()
