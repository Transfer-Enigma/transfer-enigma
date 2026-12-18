import json
from unittest.mock import AsyncMock, patch

import pytest
from data.settings.definitions import get_setting_definition
from services.routes_loading.fields_map import get_fields_config
from services.settings.seed import ensure_settings
from shared.models.setting import SettingItem
from shared.models.upoader_fields_config import (
    DEFAULT_UPLOADER_FIELDS_CONFIG,
    UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
    UPLOADER_FIELDS_CONFIG_SETTING_NAME,
    UploaderFieldsConfig,
)
from shared.orm.setting import SettingModel, SettingType
from sqlalchemy import select


def test_uploader_fields_config_definition_is_unlocked_json():
    definition = get_setting_definition(
        UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
        UPLOADER_FIELDS_CONFIG_SETTING_NAME,
    )

    assert definition is not None
    assert definition.value_type == SettingType.JSON
    assert definition.true_type_default == DEFAULT_UPLOADER_FIELDS_CONFIG
    assert definition.locked is False
    assert UploaderFieldsConfig.model_validate(DEFAULT_UPLOADER_FIELDS_CONFIG).start_point == "Пункт отправления"


async def test_ensure_settings_seeds_uploader_fields_config(sqlite_db):
    with (
        patch("services.settings.seed.get_database", return_value=sqlite_db),
        patch("services.settings.seed.set_settings_cache", new_callable=AsyncMock),
    ):
        await ensure_settings()

    async with sqlite_db.session_context() as session:
        result = await session.execute(
            select(SettingModel).where(
                SettingModel.group == UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
                SettingModel.name == UPLOADER_FIELDS_CONFIG_SETTING_NAME,
            ),
        )
        model = result.scalar_one()

    assert model.locked is False
    assert model.value_type == SettingType.JSON
    assert json.loads(model.value) == DEFAULT_UPLOADER_FIELDS_CONFIG


async def test_get_fields_config_reads_setting():
    item = SettingItem(
        group=UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
        name=UPLOADER_FIELDS_CONFIG_SETTING_NAME,
        value_type=SettingType.JSON,
        value=DEFAULT_UPLOADER_FIELDS_CONFIG,
        locked=False,
    )
    with patch(
        "services.routes_loading.fields_map.get_setting_cached",
        new_callable=AsyncMock,
        return_value=item,
    ):
        config = await get_fields_config()

    assert config == UploaderFieldsConfig.model_validate(DEFAULT_UPLOADER_FIELDS_CONFIG)


async def test_get_fields_config_requires_setting():
    with (
        patch(
            "services.routes_loading.fields_map.get_setting_cached",
            new_callable=AsyncMock,
            return_value=None,
        ),
        pytest.raises(RuntimeError, match="is not set"),
    ):
        await get_fields_config()


async def test_get_fields_config_rejects_non_object_value():
    item = SettingItem(
        group=UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
        name=UPLOADER_FIELDS_CONFIG_SETTING_NAME,
        value_type=SettingType.JSON,
        value=[],
        locked=False,
    )
    with (
        patch(
            "services.routes_loading.fields_map.get_setting_cached",
            new_callable=AsyncMock,
            return_value=item,
        ),
        pytest.raises(RuntimeError, match="must be a JSON object"),
    ):
        await get_fields_config()
