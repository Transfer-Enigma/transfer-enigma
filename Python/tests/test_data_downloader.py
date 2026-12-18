from unittest.mock import MagicMock, patch

import pytest
from services.routes_loading.data_downloader import GspreadDownloader

DATA_DOWNLOADER_SETTINGS = "services.routes_loading.data_downloader.settings"
GSPREAD_SERVICE_ACCOUNT = "services.routes_loading.data_downloader.gspread.service_account_from_dict"


def test_gspread_downloader_uses_service_account_json():
    credentials = {"type": "service_account", "project_id": "test"}
    with (
        patch(DATA_DOWNLOADER_SETTINGS) as settings,
        patch(GSPREAD_SERVICE_ACCOUNT) as service_account_from_dict,
    ):
        settings.GOOGLE_SERVICE_ACCOUNT_JSON = credentials
        client = service_account_from_dict.return_value
        client.open_by_url.return_value = MagicMock()

        GspreadDownloader("https://sheets.example.com")

    service_account_from_dict.assert_called_once_with(credentials)
    client.open_by_url.assert_called_once_with("https://sheets.example.com")


def test_gspread_downloader_requires_service_account_json():
    with (
        patch(DATA_DOWNLOADER_SETTINGS) as settings,
        patch(GSPREAD_SERVICE_ACCOUNT) as service_account_from_dict,
        pytest.raises(RuntimeError, match="GOOGLE_SERVICE_ACCOUNT_JSON"),
    ):
        settings.GOOGLE_SERVICE_ACCOUNT_JSON = None

        GspreadDownloader("https://sheets.example.com")

    service_account_from_dict.assert_not_called()
