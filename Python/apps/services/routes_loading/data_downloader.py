from io import BytesIO
from typing import Protocol

import gspread
import pandas
from gspread_dataframe import get_as_dataframe
from shared.database import settings


class DataDownloader(Protocol):
    def download_data(self, ws_name: str):
        ...


class GspreadDownloader:
    def __init__(self, gsheets_url: str):
        credentials = settings.GOOGLE_SERVICE_ACCOUNT_JSON
        if not credentials:
            raise RuntimeError("GOOGLE_SERVICE_ACCOUNT_JSON is not set")
        self.sources_gs = gspread.service_account_from_dict(credentials).open_by_url(gsheets_url)

    def download_data(self, ws_name: str):
        return get_as_dataframe(
            self.sources_gs.worksheet(ws_name),
            evaluate_formulas=True,
        )


class FileDownloader:
    def __init__(self, data_file: bytes):
        self.data_file = data_file

    def download_data(self, ws_name: str):
        return pandas.read_excel(BytesIO(self.data_file), ws_name)
