from services.crud.base import FilterDef
from services.crud.cached import CachedCRUDBase
from services.crud.exceptions import CrudForbiddenError, CrudValidationError
from shared.models.cache import CacheEntity
from shared.models.crud.settings import SettingCreate, SettingPatch
from shared.models.setting import SettingItem, parse_setting_value
from shared.models.settings import SettingType
from shared.orm.setting import SettingModel
from sqlalchemy.ext.asyncio import AsyncSession


class CRUDSetting(CachedCRUDBase[SettingModel, SettingCreate, SettingPatch]):
    model = SettingModel
    create_schema = SettingCreate
    patch_schema = SettingPatch
    patch_nullable_fields = frozenset({"description", "value"})
    cache_entity = CacheEntity.SETTINGS
    list_filters = (
        FilterDef("group", (SettingModel.group,), "like", description="Filter by group"),
        FilterDef("q", (SettingModel.name,), "like", description="Search by name"),
    )

    def cache_parts(self, model: SettingModel) -> tuple[str, ...]:
        # Same keyspace as data.setings.cached readers: settings:{group}:{name}.
        return (model.group, model.name)

    def _to_cache_dto(self, model: SettingModel) -> SettingItem:
        # Canonical DTO: the same SettingItem shape the pre-existing
        # readers/writers in data/setings/cached.py have always used.
        return SettingItem(
            group=model.group,
            name=model.name,
            value_type=model.value_type,
            value=model.value,
            locked=model.locked,
        )

    async def get(self, session: AsyncSession, id: int) -> SettingModel:  # noqa: A002
        # The cache key needs group/name, which only the row knows; take the
        # row from the DB and warm the shared keyspace on a miss.
        model = await self._load_or_404(session, id)
        backend = self._backend()
        if await backend.get(model.group, model.name) is None:
            await self._set_cached(backend, model)
        return model

    @staticmethod
    def _validate_value(value: str | None, value_type: SettingType | None) -> None:
        if value is None:
            return
        try:
            parse_setting_value(value, value_type)
        except (ValueError, TypeError) as exc:
            raise CrudValidationError(f"Invalid value for type {value_type}: {exc}") from exc

    @staticmethod
    def _check_locked(model: SettingModel, **changes: object) -> None:
        if not model.locked:
            return
        if "group" in changes and changes["group"] != model.group:
            raise CrudForbiddenError("Cannot rename locked setting")
        if "name" in changes and changes["name"] != model.name:
            raise CrudForbiddenError("Cannot rename locked setting")
        if "value_type" in changes and changes["value_type"] != model.value_type:
            raise CrudForbiddenError("Cannot change type of locked setting")

    def validate_create(self, data: SettingCreate) -> None:
        self._validate_value(data.value, data.value_type)

    def validate_update(self, model: SettingModel, data: SettingCreate) -> None:
        self._validate_value(data.value, data.value_type)
        self._check_locked(
            model, group=data.group, name=data.name, value_type=data.value_type
        )

    def validate_patch(self, model: SettingModel, data: SettingPatch) -> None:
        changes: dict[str, object] = {}
        if data.group is not None:
            changes["group"] = data.group
        if data.name is not None:
            changes["name"] = data.name
        if data.value_type is not None:
            changes["value_type"] = data.value_type
        self._check_locked(model, **changes)
        if data.value is not None:
            self._validate_value(data.value, data.value_type or model.value_type)

    async def before_delete(self, session: AsyncSession, model: SettingModel) -> None:
        if model.locked:
            raise CrudForbiddenError("Cannot delete locked setting")


crud_settings = CRUDSetting()
