from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.services import ServiceCreate, ServicePatch
from shared.orm.service import ServiceModel


class CRUDService(CRUDBase[ServiceModel, ServiceCreate, ServicePatch]):
    model = ServiceModel
    create_schema = ServiceCreate
    patch_schema = ServicePatch
    list_filters = (
        FilterDef(
            "q",
            (ServiceModel.name, ServiceModel.internal_name),
            "like",
            description="Search by name or internal_name",
        ),
    )


crud_services = CRUDService()
