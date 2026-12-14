"""Seasonality and season-by-season dryness for Somalia from the raw data on blob.

Seasons: Gu = March-May, Deyr = October-December. Gu follows the HCT task team's drought
proposal and the WFP SPI model (March-May); some SWALIM bulletins use April-June.
SPI-3 and CDI are read at the last month of each season (May, December), so SPI-3
covers exactly the season's three months.

Outputs (projects container, dev):
  {PROJECT_PREFIX}/processed/swalim/rainfall_adm1_monthly.parquet
  {PROJECT_PREFIX}/processed/swalim/{product}_district_monthly.parquet
  {PROJECT_PREFIX}/processed/history/season_indicators.parquet
"""

import io
import json
import re

import geopandas as gpd
import numpy as np
import ocha_stratus as stratus
import pandas as pd
import rasterio
from rasterio.features import rasterize

from som_drought.constants import PROJECT_PREFIX, STAGE

RAW = f"{PROJECT_PREFIX}/raw"
PROC = f"{PROJECT_PREFIX}/processed"
SEASONS = {"Gu": (3, 4, 5), "Deyr": (10, 11, 12)}
SEASON_END = {"Gu": 5, "Deyr": 12}


def _blobs(prefix: str) -> list[str]:
    cc = stratus.get_container_client(stage=STAGE)
    return sorted(b.name for b in cc.list_blobs(name_starts_with=prefix) if b.size)


def _ym(name: str) -> tuple[int, int]:
    y, m = re.search(r"_(\d{4})_(\d{2})\.\w+$", name).groups()
    return int(y), int(m)


def adm1() -> gpd.GeoDataFrame:
    gdf = stratus.codab.load_codab_from_fieldmaps("SOM", 1)
    return gdf.to_crs(4326)


def rainfall_adm1_monthly(save: bool = True) -> pd.DataFrame:
    """Mean monthly rainfall (mm) per region and nationally, from SWALIM's CHIRPS rasters.

    Means are over the 0.05 degree pixels whose centre falls in the area (unweighted:
    pixel areas differ by under 2% across Somalia's latitudes).
    """
    regions = adm1()
    names = _blobs(f"{RAW}/swalim/rainfall/geotiff/")
    masks, rows = None, []
    for name in names:
        y, m = _ym(name)
        with rasterio.open(io.BytesIO(stratus.load_blob_data(name, stage=STAGE))) as src:
            arr = src.read(1).astype("float64")
            if src.nodata is not None:
                arr[arr == src.nodata] = np.nan
            if masks is None:
                shape, transform = arr.shape, src.transform
                masks = {
                    r.adm1_src: rasterize(
                        [(r.geometry, 1)], out_shape=shape, transform=transform
                    ).astype(bool)
                    for r in regions.itertuples()
                }
                national = np.logical_or.reduce(list(masks.values()))
            elif (arr.shape, src.transform) != (shape, transform):
                raise ValueError(f"grid changed at {name}")
        for pcode, mask in masks.items():
            rows.append({"year": y, "month": m, "pcode": pcode, "rain_mm": np.nanmean(arr[mask])})
        rows.append({"year": y, "month": m, "pcode": "SO", "rain_mm": np.nanmean(arr[national])})
    df = pd.DataFrame(rows)
    names_map = dict(zip(regions.adm1_src, regions.adm1_name))
    df["region"] = df.pcode.map(names_map).fillna("Somalia")
    if save:
        stratus.upload_parquet_to_blob(
            df, f"{PROC}/swalim/rainfall_adm1_monthly.parquet", stage=STAGE
        )
    return df


def swalim_district_monthly(product: str, save: bool = True) -> pd.DataFrame:
    frames = []
    for name in _blobs(f"{RAW}/swalim/{product}/district/"):
        y, m = _ym(name)
        d = pd.read_csv(io.BytesIO(stratus.load_blob_data(name, stage=STAGE)))
        frames.append(d.assign(year=y, month=m))
    df = pd.concat(frames, ignore_index=True)
    if save:
        stratus.upload_parquet_to_blob(
            df, f"{PROC}/swalim/{product}_district_monthly.parquet", stage=STAGE
        )
    return df


def swalim_national(product: str) -> pd.DataFrame:
    name = _blobs(f"{RAW}/swalim/{product}/swalim_{product}_national_")[-1]
    return pd.DataFrame(json.loads(stratus.load_blob_data(name, stage=STAGE))["series"])


def asi_gu_national() -> pd.DataFrame:
    """FAO ASIS end-of-season ASI for the first season (Gu), national ('ALL') rows."""
    name = _blobs(f"{RAW}/fao_asis/")
    name = [n for n in name if n.endswith("ASI_AnnualSummary_Season1_data.csv")][-1]
    d = pd.read_csv(io.BytesIO(stratus.load_blob_data(name, stage=STAGE)))
    d = d[d.PROVINCE == "ALL"]
    return pd.DataFrame(
        {"year": d.YEAR.astype(int), "season": "Gu", "asi_pct": d.DATA.astype(float)}
    )


def season_indicators(rain: pd.DataFrame, spi_d: pd.DataFrame, save: bool = True) -> pd.DataFrame:
    """One row per season: national value of each indicator."""
    nat = rain[rain.pcode == "SO"]
    out = []
    for season, months in SEASONS.items():
        r = nat[nat.month.isin(months)].groupby("year")
        tot = r.rain_mm.sum()[r.size() == 3]
        base = tot.loc[2001:2025].mean()
        out.append(
            pd.DataFrame(
                {
                    "year": tot.index,
                    "season": season,
                    "rain_mm": tot.values,
                    "rain_pct_avg": 100 * tot.values / base,
                }
            )
        )
    df = pd.concat(out)

    end = pd.DataFrame([(s, m) for s, m in SEASON_END.items()], columns=["season", "month"])
    spi_n = swalim_national("spi3").merge(end, on="month")
    cdi_n = swalim_national("cdi").merge(end, on="month")
    cdi_n["cdi_pct_moderate_plus"] = cdi_n[["pct_moderate", "pct_severe", "pct_extreme"]].sum(
        axis=1
    )
    spi_dist = (
        spi_d.merge(end, on="month")
        .assign(dry=lambda x: x.mean_value <= -1.0)
        .groupby(["year", "season"])
        .agg(spi_pct_districts_le_m1=("dry", lambda s: 100 * s.mean()), n_districts=("dry", "size"))
        .reset_index()
    )
    df = (
        df.merge(
            spi_n[["year", "season", "areal_mean"]].rename(columns={"areal_mean": "spi3_mean"}),
            on=["year", "season"],
            how="outer",
        )
        .merge(spi_dist, on=["year", "season"], how="outer")
        .merge(
            cdi_n[["year", "season", "areal_mean", "cdi_pct_moderate_plus"]].rename(
                columns={"areal_mean": "cdi_mean"}
            ),
            on=["year", "season"],
            how="outer",
        )
        .merge(asi_gu_national(), on=["year", "season"], how="outer")
        .sort_values(["year", "season"], ascending=[True, False])
        .reset_index(drop=True)
    )
    if save:
        stratus.upload_parquet_to_blob(df, f"{PROC}/history/season_indicators.parquet", stage=STAGE)
    return df


def ipc_national(save: bool = True) -> pd.DataFrame:
    """National IPC figures per analysis: current period and first projection, by phase."""
    names = _blobs(f"{RAW}/ipc/")
    latest = max(n.split("/")[3] for n in names)  # download date folder
    rows = []
    for name in [n for n in names if f"/ipc/{latest}/som_ipc_population_" in n]:
        for a in json.loads(stratus.load_blob_data(name, stage=STAGE)):
            if a.get("condition") != "A":
                continue
            for period, sfx, dates in (
                ("current", "", a.get("current_period_dates")),
                ("projection", "_projected", a.get("projected_period_dates")),
            ):
                if not dates or a.get(f"phase3_population{sfx}") is None:
                    continue
                start, end = (pd.to_datetime(x.strip(), format="%b %Y") for x in dates.split("-"))
                rows.append(
                    {
                        "analysis_id": a["id"],
                        "title": a["title"],
                        "analysis_date": a["analysis_date"],
                        "period": period,
                        "period_start": start,
                        "period_end": end,
                        "population": a.get(f"estimated_population{sfx}") or a.get("population"),
                        **{f"phase{k}": a.get(f"phase{k}_population{sfx}") for k in (3, 4, 5)},
                    }
                )
    df = pd.DataFrame(rows).drop_duplicates(["analysis_id", "period"]).sort_values("period_start")
    df["phase3plus"] = df[["phase3", "phase4", "phase5"]].sum(axis=1)
    if save:
        stratus.upload_parquet_to_blob(df, f"{PROC}/ipc/ipc_national.parquet", stage=STAGE)
    return df


def fewsnet_current_shares(save: bool = True) -> pd.DataFrame:
    """Per FEWS NET round, share of classified areas (livelihood zone x district units, no IDP
    camps) in Phase 3+ and Phase 4+ in the current situation. Every row counts at its phase,
    including those marked '!' (phase held down by humanitarian assistance)."""
    name = [n for n in _blobs(f"{RAW}/fewsnet/") if n.endswith("som_fewsnet_ipcphase.csv")][-1]
    d = pd.read_csv(
        io.BytesIO(stratus.load_blob_data(name, stage=STAGE)),
        encoding="utf-8-sig",
        low_memory=False,
    )
    d = d[(d.scenario == "CS") & (d.unit_type == "fsc_admin_lhz") & d.value.between(1, 5)]
    d = d[d.classification_scale != "IPC Highest Household"]
    d["round"] = pd.to_datetime(d.projection_start)
    g = d.groupby("round")
    df = pd.DataFrame(
        {
            "n_units": g.fnid.nunique(),
            "pct_phase3plus": g.value.apply(lambda v: 100 * (v >= 3).mean()),
            "pct_phase4plus": g.value.apply(lambda v: 100 * (v >= 4).mean()),
            "n_phase5": g.value.apply(lambda v: int((v >= 5).sum())),
        }
    ).reset_index()
    if save:
        stratus.upload_parquet_to_blob(
            df, f"{PROC}/fewsnet/fewsnet_current_shares.parquet", stage=STAGE
        )
    return df


COAST = ["SO22", "SO23", "SO27", "SO28"]  # Banadir, Lower Shabelle, Middle Juba, Lower Juba


def region_pixel_counts() -> pd.Series:
    """Rainfall-grid pixels per region (pixel-centre rule), to average regions as one area."""
    name = _blobs(f"{RAW}/swalim/rainfall/geotiff/")[-1]
    with rasterio.open(io.BytesIO(stratus.load_blob_data(name, stage=STAGE))) as src:
        shape, transform = src.shape, src.transform
    regions = adm1()
    return pd.Series(
        {
            r.adm1_src: int(
                rasterize([(r.geometry, 1)], out_shape=shape, transform=transform).sum()
            )
            for r in regions.itertuples()
        }
    )


def coast_season_indicators(
    rain: pd.DataFrame, spi_d: pd.DataFrame, cdi_d: pd.DataFrame, save: bool = True
) -> pd.DataFrame:
    """Season indicators for the southern coast regions taken together.

    Rainfall: pixel-weighted mean of the four regions. SPI-3: share of the coast's districts
    at -1.0 or below. CDI: share of the coast's area in moderate drought or worse, weighting
    each district's class shares by its area (COD boundaries)."""
    px = region_pixel_counts()[COAST]
    r = rain[rain.pcode.isin(COAST)].assign(w=lambda x: x.pcode.map(px))
    coast = (
        r.groupby(["year", "month"])
        .apply(lambda x: np.average(x.rain_mm, weights=x.w))
        .rename("rain_mm")
    )
    coast = coast.reset_index()
    out = []
    for season, months in SEASONS.items():
        g = coast[coast.month.isin(months)].groupby("year")
        tot = g.rain_mm.sum()[g.size() == 3]
        base = tot.loc[2001:2025].mean()
        out.append(
            pd.DataFrame(
                {"year": tot.index, "season": season, "rain_pct_avg": 100 * tot.values / base}
            )
        )
    df = pd.concat(out)

    end = pd.DataFrame([(s, m) for s, m in SEASON_END.items()], columns=["season", "month"])
    in_coast = lambda d: d[d.pcode.str[:4].isin(COAST)].merge(end, on="month")
    spi = (
        in_coast(spi_d)
        .assign(dry=lambda x: x.mean_value <= -1.0)
        .groupby(["year", "season"])
        .dry.mean()
        .mul(100)
        .rename("spi_pct_districts_le_m1")
    )
    adm2 = stratus.codab.load_codab_from_fieldmaps("SOM", 2).to_crs(6933)  # equal-area
    area = pd.Series(adm2.geometry.area.values, index=adm2.adm2_src)
    c = in_coast(cdi_d).assign(
        a=lambda x: x.pcode.map(area),
        mod=lambda x: x[["pct_moderate", "pct_severe", "pct_extreme"]].sum(axis=1),
    )
    cdi = (
        c.groupby(["year", "season"])
        .apply(lambda x: np.average(x["mod"], weights=x.a))
        .rename("cdi_pct_moderate_plus")
    )
    df = (
        df.merge(spi.reset_index(), on=["year", "season"], how="outer")
        .merge(cdi.reset_index(), on=["year", "season"], how="outer")
        .sort_values(["year", "season"], ascending=[True, False])
        .reset_index(drop=True)
    )
    if save:
        stratus.upload_parquet_to_blob(
            df, f"{PROC}/history/coast_season_indicators.parquet", stage=STAGE
        )
    return df
