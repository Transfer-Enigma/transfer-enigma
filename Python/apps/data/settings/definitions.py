from shared.models.settings import SettingDefinition
from shared.models.upoader_fields_config import (
    DEFAULT_UPLOADER_FIELDS_CONFIG,
    UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
    UPLOADER_FIELDS_CONFIG_SETTING_NAME,
)
from shared.orm.setting import SettingType

SETTING_DEFINITIONS: list[SettingDefinition] = [
    SettingDefinition(
        group="feature-flag",
        name="hide-sea-soc",
        value_type=SettingType.BOOL,
        true_type_default=False,
        description="Hide sea SOC segments from combined sea+rail route calculation",
    ),
    SettingDefinition(
        group="feature-flag",
        name="rail-direct",
        value_type=SettingType.BOOL,
        true_type_default=True,
        description="Enable RAIL direct route calculation",
    ),
    SettingDefinition(
        group="feature-flag",
        name="sea-direct",
        value_type=SettingType.BOOL,
        true_type_default=True,
        description="Enable SEA direct route calculation",
    ),
    SettingDefinition(
        group="feature-flag",
        name="sea-rail",
        value_type=SettingType.BOOL,
        true_type_default=True,
        description="Enable SEA→RAIL combined route calculation",
    ),
    SettingDefinition(
        group="feature-flag",
        name="rail-sea",
        value_type=SettingType.BOOL,
        true_type_default=False,  # TODO: make 'True' when logic will be production-ready
        description="Enable RAIL→SEA combined route calculation",
    ),
    SettingDefinition(
        group="feature-flag",
        name="head-truck",
        value_type=SettingType.BOOL,
        true_type_default=True,
        description="Enable FROM DOOR",
    ),
    SettingDefinition(
        group="feature-flag",
        name="tail-truck",
        value_type=SettingType.BOOL,
        true_type_default=True,
        description="Enable TO DOOR",
    ),
    SettingDefinition(
        group="feature-flag",
        name="demo-excluded-fields",
        value_type=SettingType.JSON,
        true_type_default=["company"],
        description="List of fields to blur for demo users",
    ),
    SettingDefinition(
        group=UPLOADER_FIELDS_CONFIG_SETTING_GROUP,
        name=UPLOADER_FIELDS_CONFIG_SETTING_NAME,
        value_type=SettingType.JSON,
        true_type_default=DEFAULT_UPLOADER_FIELDS_CONFIG,
        description="Mapping of uploader config fields to spreadsheet columns",
        locked=False,
    ),
]


def get_setting_definitions() -> list[SettingDefinition]:
    return SETTING_DEFINITIONS


def get_setting_definition(group: str, name: str) -> SettingDefinition | None:
    for defn in SETTING_DEFINITIONS:
        if defn.group == group and defn.name == name:
            return defn
    return None
