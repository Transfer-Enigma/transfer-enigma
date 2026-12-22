from services.crud.base import CRUDBase, FilterDef
from shared.models.crud.cache_policies import CachePolicyPatch
from shared.orm.cache_policy import CachePolicyModel


class CRUDCachePolicies(CRUDBase[CachePolicyModel, CachePolicyPatch, CachePolicyPatch]):
    # Only list/get/patch are exposed; create/update stay bound to the patch
    # DTO because the factory never registers them for this resource.
    model = CachePolicyModel
    create_schema = CachePolicyPatch
    patch_schema = CachePolicyPatch
    list_filters = (
        FilterDef("source", (CachePolicyModel.source,), "like", description="Filter by source"),
        FilterDef("entity", (CachePolicyModel.entity,), "eq", description="Filter by entity"),
    )


crud_cache_policies = CRUDCachePolicies()
