"""Download IPC and FEWS NET acute food insecurity data for Somalia, untouched, to blob.

- IPC API (api.ipcinfo.org, needs IPC_API_KEY): `/population` asked one year at a time
  (a call without a year range returns 2021 onward only), plus the `/analyses` registry.
  Stored as the JSON the API returns.
- FEWS NET Data Warehouse: the `ipcphase.csv` export for Somalia (every classification
  round, unit and scenario), stored as the CSV FEWS NET returns.

Each run is stored under its download date, because both sources revise past rounds.

Blob layout (projects container, dev):
  {PROJECT_PREFIX}/raw/ipc/{YYYY-MM-DD}/som_ipc_population_{year}.json
  {PROJECT_PREFIX}/raw/ipc/{YYYY-MM-DD}/som_ipc_analyses.json
  {PROJECT_PREFIX}/raw/fewsnet/{YYYY-MM-DD}/som_fewsnet_ipcphase.csv
"""

import datetime as dt
import os

import ocha_stratus as stratus

from som_drought.constants import (
    FDW_COUNTRY,
    FDW_IPCPHASE_CSV,
    IPC_API,
    IPC_COUNTRY,
    IPC_FIRST_YEAR,
    PROJECT_PREFIX,
    STAGE,
)
from som_drought.raw import _get


def load_ipc(last_year: int | None = None) -> list[str]:
    key = os.environ["IPC_API_KEY"]
    today = dt.date.today()
    last_year = last_year or today.year
    base = f"{PROJECT_PREFIX}/raw/ipc/{today.isoformat()}"
    out = []
    for year in range(IPC_FIRST_YEAR, last_year + 1):
        params = {"country": IPC_COUNTRY, "start": year, "end": year, "format": "json", "key": key}
        r = _get(f"{IPC_API}/population", params)
        if not isinstance(r.json(), list):
            raise TypeError(f"unexpected IPC response for {year}")
        name = f"{base}/som_ipc_population_{year}.json"
        stratus.upload_blob_data(r.content, name, stage=STAGE, content_type="application/json")
        out.append(name)
    r = _get(f"{IPC_API}/analyses", {"country": IPC_COUNTRY, "format": "json", "key": key})
    name = f"{base}/som_ipc_analyses.json"
    stratus.upload_blob_data(r.content, name, stage=STAGE, content_type="application/json")
    out.append(name)
    return out


def load_fewsnet() -> str:
    r = _get(FDW_IPCPHASE_CSV, {"country_code": FDW_COUNTRY}, timeout=600)
    head = r.text[:200].lower()
    if "fnid" not in head or "scenario" not in head:
        raise ValueError(f"unexpected FEWS NET CSV header: {r.text[:120]!r}")
    name = f"{PROJECT_PREFIX}/raw/fewsnet/{dt.date.today().isoformat()}/som_fewsnet_ipcphase.csv"
    stratus.upload_blob_data(r.content, name, stage=STAGE, content_type="text/csv")
    return name
