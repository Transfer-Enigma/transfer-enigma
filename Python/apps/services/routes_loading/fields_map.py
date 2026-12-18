from data.settings.cached import get_setting_cached
from shared.models.upoader_fields_config import (
    UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
    UPLOADER_FIELDS_CONFIG_SETTING_NAME,
    UploaderFieldsConfig,
)


async def get_fields_config() -> UploaderFieldsConfig:
    setting = await get_setting_cached(
        UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
        UPLOADER_FIELDS_CONFIG_SETTING_NAME,
    )
    setting_key = f"{UPLOADER_FIELDS_CONFIG_SETTING_GROUP}:{UPLOADER_FIELDS_CONFIG_SETTING_NAME}"
    if setting is None:
        raise RuntimeError(f"Setting {setting_key} is not set")
    if not isinstance(setting.value, dict):
        raise RuntimeError(f"Setting {setting_key} must be a JSON object")
    return UploaderFieldsConfig.model_validate(setting.value)
