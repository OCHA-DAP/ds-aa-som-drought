"""Download raw drought monitoring data for Somalia and store it untouched on blob.

Sources
- FAO SWALIM Somalia Drought Monitor (cdi.faoswalim.org): monthly rasters (GeoTIFF) and
  district statistics (CSV, 74 districts with p-codes) per product, plus the national
  monthly series (JSON). The months on offer are read from SWALIM's GeoServer
  capabilities (layers `swalim_drought:{product}_{YYYY}_{MM}`).
- FAO GIEWS ASIS country files for Somalia: ASI and VHI by region (CSV). FAO overwrites
  these files in place, so each download is stored under its download date.

Blob layout (projects container, dev):
  {PROJECT_PREFIX}/raw/swalim/{product}/geotiff/swalim_{product}_{YYYY}_{MM}.tif
  {PROJECT_PREFIX}/raw/swalim/{product}/district/swalim_{product}_district_{YYYY}_{MM}.csv
  {PROJECT_PREFIX}/raw/swalim/{product}/swalim_{product}_national_{YYYY-MM-DD}.json
  {PROJECT_PREFIX}/raw/fao_asis/{YYYY-MM-DD}/{file name}
"""

import datetime as dt
import re
import time

import ocha_stratus as stratus
import requests

from som_drought.constants import (
    FAO_ASIS_BASE,
    FAO_ASIS_FILES,
    PROJECT_PREFIX,
    STAGE,
    SWALIM_API,
    SWALIM_NO_DISTRICT_STATS,
    SWALIM_WMS_CAPS,
)

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "ds-aa-som-drought (OCHA Centre for Humanitarian Data)"
PAUSE_S = 0.5  # between requests to SWALIM


def _get(
    url: str, params: dict | None = None, timeout: int = 120, tries: int = 4
) -> requests.Response:
    for i in range(tries):
        try:
            r = SESSION.get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
            if r.status_code == 404:
                r.raise_for_status()
        except requests.RequestException:
            if i == tries - 1:
                raise
        time.sleep(5 * (i + 1))
    r.raise_for_status()
    return r


def existing_blobs(prefix: str) -> set[str]:
    cc = stratus.get_container_client(stage=STAGE)
    return {b.name for b in cc.list_blobs(name_starts_with=prefix)}


def swalim_months(product: str) -> list[tuple[int, int]]:
    """(year, month) pairs SWALIM serves for a product, oldest first."""
    caps = _get(SWALIM_WMS_CAPS).text
    pat = re.compile(rf"<Name>swalim_drought:{re.escape(product)}_(\d{{4}})_(\d{{2}})</Name>")
    return sorted({(int(y), int(m)) for y, m in pat.findall(caps)})


def _check_tiff(content: bytes) -> None:
    if content[:4] not in (b"II*\x00", b"II+\x00", b"MM\x00*", b"MM\x00+"):
        raise ValueError("response is not a TIFF")


def _check_district_csv(text: str) -> None:
    header = text.splitlines()[0] if text else ""
    if not header.startswith("pcode,district,region,mean_value"):
        raise ValueError(f"unexpected district CSV header: {header[:80]!r}")


def load_swalim(
    product: str, refresh_last: int = 2, months: list[tuple[int, int]] | None = None
) -> dict:
    """Upload every SWALIM month for `product` not yet on blob.

    The latest `refresh_last` months are always re-downloaded, because SWALIM marks the
    current month preliminary until the final CHIRPS release.
    """
    base = f"{PROJECT_PREFIX}/raw/swalim/{product}"
    have = existing_blobs(base + "/")
    months = months if months is not None else swalim_months(product)
    refresh = set(months[-refresh_last:]) if refresh_last else set()
    done = {"geotiff": 0, "district": 0, "skipped": 0}

    for y, m in months:
        tif = f"{base}/geotiff/swalim_{product}_{y}_{m:02d}.tif"
        csv = f"{base}/district/swalim_{product}_district_{y}_{m:02d}.csv"
        params = {"product": product, "year": y, "month": m}
        if tif not in have or (y, m) in refresh:
            r = _get(f"{SWALIM_API}/rasters/download/geotiff/", params)
            _check_tiff(r.content)
            stratus.upload_blob_data(r.content, tif, stage=STAGE, content_type="image/tiff")
            done["geotiff"] += 1
            time.sleep(PAUSE_S)
        else:
            done["skipped"] += 1
        if product not in SWALIM_NO_DISTRICT_STATS and (csv not in have or (y, m) in refresh):
            r = _get(f"{SWALIM_API}/stats/district/download.csv", params)
            _check_district_csv(r.text)
            stratus.upload_blob_data(r.content, csv, stage=STAGE, content_type="text/csv")
            done["district"] += 1
            time.sleep(PAUSE_S)

    done["months"] = len(months)
    done["first"], done["last"] = months[0], months[-1]
    if product in SWALIM_NO_DISTRICT_STATS:
        return done
    today = dt.date.today().isoformat()
    r = _get(f"{SWALIM_API}/stats/national/", {"product": product})
    if not r.json().get("series"):
        raise ValueError(f"empty national series for {product}")
    stratus.upload_blob_data(
        r.content,
        f"{base}/swalim_{product}_national_{today}.json",
        stage=STAGE,
        content_type="application/json",
    )
    return done


def load_fao_asis() -> list[str]:
    """Upload today's copy of each FAO ASIS Somalia file."""
    today = dt.date.today().isoformat()
    out = []
    for path in FAO_ASIS_FILES:
        r = _get(f"{FAO_ASIS_BASE}/{path}")
        if not r.text.lstrip().startswith(("Indicator", '"CROP_MASK"', "CROP_MASK")):
            raise ValueError(f"unexpected content for {path}: {r.text[:80]!r}")
        name = f"{PROJECT_PREFIX}/raw/fao_asis/{today}/{path.split('/')[-1]}"
        stratus.upload_blob_data(r.content, name, stage=STAGE, content_type="text/csv")
        out.append(name)
    return out
