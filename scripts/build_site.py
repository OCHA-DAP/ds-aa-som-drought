"""Build the Pages site into _site/ from the processed tables on blob.

    uv run scripts/build_site.py

_site/index.html                   landing page
_site/drought-history/index.html   seasonality, driest seasons, food insecurity
_site/assets/plotly.min.js         bundled so the page works without a CDN
"""

import datetime as dt
import json
import shutil
import urllib.request
from pathlib import Path

import ocha_stratus as stratus
import pandas as pd
import shapely
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient

from som_drought import history as h
from som_drought.constants import STAGE

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "pages"
SITE = ROOT / "_site"
FIRST_YEAR = 2003  # first year all three SWALIM products cover
CLIM = (2001, 2025)
PLOTLY = "plotly-2.35.2.min.js"
PLOTLY_CACHE = ROOT / "data" / PLOTLY

# indicator key, short label, label, unit, True if a higher value is drier
INDICATORS = [
    ("rain_pct_avg", "Rainfall", "Rainfall (% of 2001-2025 average)", "% of average", False),
    (
        "spi_pct_districts_le_m1",
        "SPI-3",
        "SPI-3: districts at -1.0 or below",
        "% of districts",
        True,
    ),
    ("cdi_pct_moderate_plus", "CDI", "CDI: area in moderate drought or worse", "% of area", True),
    ("asi_pct", "ASI", "ASI: cropland under stress", "% of cropland", True),
]


def seasonality(rain: pd.DataFrame) -> dict:
    r = rain[rain.year.between(*CLIM)]
    clim = r.groupby(["pcode", "region", "month"]).rain_mm.mean().reset_index()
    nat = clim[clim.pcode == "SO"].sort_values("month")
    reg = clim[clim.pcode != "SO"].sort_values(["pcode", "month"])
    regions = reg.drop_duplicates("pcode")[["pcode", "region"]]
    z = [reg[reg.pcode == p].rain_mm.round(1).tolist() for p in regions.pcode]
    return {
        "national": nat.rain_mm.round(1).tolist(),
        "regions": regions.region.tolist(),
        "z": z,
        "n_years": int(r.year.nunique()),
    }


def seasons_payload(s: pd.DataFrame) -> dict:
    out = {}
    for season in ("Gu", "Deyr"):
        d = s[(s.season == season) & (s.year >= FIRST_YEAR)].set_index("year").sort_index()
        rows = []
        for key, short, label, unit, higher_dry in INDICATORS:
            if key not in d or d[key].notna().sum() == 0:
                continue
            v = d[key]
            rank = v.rank(ascending=not higher_dry, method="min")
            rows.append(
                {
                    "key": key,
                    "short": short,
                    "label": label,
                    "unit": unit,
                    "years": [int(y) for y in v.index],
                    "values": [None if pd.isna(x) else round(float(x), 1) for x in v],
                    "ranks": [None if pd.isna(x) else int(x) for x in rank],
                    "n": int(v.notna().sum()),
                    "first": int(v.dropna().index.min()),
                    "last": int(v.dropna().index.max()),
                }
            )
        out[season] = rows
    return out


def common_driest(rows: list[dict], top: int = 5) -> list[dict]:
    """Seasons in the `top` driest of at least all-but-one of the indicators that cover them."""
    years = sorted({y for r in rows for y, v in zip(r["years"], r["values"]) if v is not None})
    res = []
    for y in years:
        cov = [r for r in rows if y in r["years"] and r["values"][r["years"].index(y)] is not None]
        hits = [r["label"] for r in cov if r["ranks"][r["years"].index(y)] <= top]
        if len(cov) >= 2 and len(hits) >= len(cov) - 1 and len(hits) >= 2:
            res.append({"year": y, "hits": len(hits), "of": len(cov)})
    return res


def orient_clockwise(g):
    if isinstance(g, Polygon):
        return orient(g, sign=-1.0)
    if isinstance(g, MultiPolygon):
        return MultiPolygon([orient(p, sign=-1.0) for p in g.geoms])
    return g


def district_payload(rain2: pd.DataFrame) -> dict:
    """District seasonality (2001-2025 averages) and simplified boundaries for the maps."""
    c = (
        rain2[rain2.year.between(*CLIM)]
        .groupby(["pcode", "district", "region", "month"])
        .rain_mm.mean()
        .unstack()
    )
    ann = c.sum(axis=1)

    def share(ms: tuple[int, ...]) -> pd.Series:
        return (100 * c[list(ms)].sum(axis=1) / ann).round(1)

    gdf = stratus.codab.load_codab_from_fieldmaps("SOM", 2).to_crs(4326)
    # Plotly's map drawing is spherical: rings must run clockwise, or a district is drawn as
    # the whole globe minus its shape. Round first, then orient, so rounding cannot flip a ring.
    geom = shapely.set_precision(gdf.geometry.simplify(0.005, preserve_topology=True).values, 0.001)
    gdf["geometry"] = [orient_clockwise(g) for g in geom]
    gj = json.loads(
        gdf.rename(columns={"adm2_src": "pcode"})[["pcode", "geometry"]].to_json(drop_id=True)
    )
    idx = c.index.to_frame(index=False)
    return {
        "pcode": idx.pcode.tolist(),
        "district": idx.district.tolist(),
        "region": idx.region.tolist(),
        "annual": ann.round(0).tolist(),
        "mam": share((3, 4, 5)).tolist(),
        "amj": share((4, 5, 6)).tolist(),
        "ond": share((10, 11, 12)).tolist(),
        "geojson": gj,
    }


# column key, indicator, threshold label, test on the district value
THRESHOLDS = [
    ("rain_t3", "Rainfall", "Driest third", None),
    ("rain_t5", "Rainfall", "Driest fifth", None),
    ("rain_p60", "Rainfall", "Below 60% of average", None),
    ("spi_m1", "SPI-3", "-1.0 or below", lambda v: v <= -1.0),
    ("spi_m15", "SPI-3", "-1.5 or below", lambda v: v <= -1.5),
    ("spi_m2", "SPI-3", "-2.0 or below", lambda v: v <= -2.0),
    ("cdi_08", "CDI", "Below 0.8", lambda v: v < 0.8),
    ("cdi_06", "CDI", "Below 0.6", lambda v: v < 0.6),
    ("cdi_04", "CDI", "Below 0.4", lambda v: v < 0.4),
    ("cdi_065", "CDI, drought plan", "0.65 or below", lambda v: v <= 0.65),
    ("cdi_060", "CDI, drought plan", "0.60 or below", lambda v: v <= 0.60),
]


def district_counts(rain2: pd.DataFrame, spi: pd.DataFrame, cdi: pd.DataFrame) -> dict:
    """Per season, the number of districts past each threshold.

    Rainfall: the season total against the district's own 2001-2025 season totals (driest
    third = below the 33rd percentile, driest fifth = below the 20th, below 60% of the 2001-2025
    average). SPI-3 and CDI: the
    district mean at the season's last month (May, December).
    """
    out = {"n_districts": int(rain2.pcode.nunique()), "columns": [], "seasons": {}}
    out["columns"] = [{"key": k, "indicator": i, "label": lab} for k, i, lab, _ in THRESHOLDS]
    for season, months in h.SEASONS.items():
        r = rain2[rain2.month.isin(months)].groupby(["pcode", "year"]).rain_mm.agg(["sum", "size"])
        r = r[r["size"] == len(months)]["sum"].rename("tot").reset_index()
        q = (
            r[r.year.between(*CLIM)]
            .groupby("pcode")
            .tot.quantile([1 / 3, 0.2])
            .unstack()
            .rename(columns={1 / 3: "q3", 0.2: "q5"})
        )
        q["avg"] = r[r.year.between(*CLIM)].groupby("pcode").tot.mean()
        r = r.merge(q, on="pcode")
        cnt = pd.DataFrame(
            {
                "rain_t3": (r.tot < r.q3).groupby(r.year).sum(),
                "rain_t5": (r.tot < r.q5).groupby(r.year).sum(),
                "rain_p60": (r.tot < 0.6 * r.avg).groupby(r.year).sum(),
            }
        )
        end = h.SEASON_END[season]
        for key, ind, _, test in THRESHOLDS:
            if test is None:
                continue
            d = spi if ind == "SPI-3" else cdi  # every other test is a CDI one
            d = d[d.month == end]
            cnt[key] = test(d.mean_value).groupby(d.year).sum()
        cnt = cnt[cnt.index >= FIRST_YEAR].sort_index()
        out["seasons"][season] = {
            "years": [int(y) for y in cnt.index],
            **{k: [None if pd.isna(v) else int(v) for v in cnt[k]] for k, *_ in THRESHOLDS},
        }
    return out


def ipc_payload(i: pd.DataFrame) -> dict:
    cur = (
        i[i.period == "current"]
        .sort_values("analysis_id")
        .drop_duplicates("period_start", keep="last")
    )
    cur = cur.sort_values("period_start")
    return {
        "x": cur.period_start.dt.strftime("%Y-%m-%d").tolist(),
        "end": cur.period_end.dt.strftime("%Y-%m-%d").tolist(),
        "title": cur.title.tolist(),
        **{f"p{k}": (cur[f"phase{k}"].fillna(0) / 1e6).round(3).tolist() for k in (3, 4, 5)},
    }


def fewsnet_payload(f: pd.DataFrame) -> dict:
    return {
        "x": f["round"].dt.strftime("%Y-%m-%d").tolist(),
        "p3": f.pct_phase3plus.round(1).tolist(),
        "p4": f.pct_phase4plus.round(1).tolist(),
        "n": f.n_units.tolist(),
    }


def plotly_asset(dest: Path) -> None:
    if not PLOTLY_CACHE.exists():
        PLOTLY_CACHE.parent.mkdir(exist_ok=True)
        urllib.request.urlretrieve(f"https://cdn.plot.ly/{PLOTLY}", PLOTLY_CACHE)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(PLOTLY_CACHE, dest / "plotly.min.js")


def main() -> None:
    rain = stratus.load_parquet_from_blob(
        f"{h.PROC}/swalim/rainfall_adm1_monthly.parquet", stage=STAGE
    )
    s = stratus.load_parquet_from_blob(f"{h.PROC}/history/season_indicators.parquet", stage=STAGE)
    seasons = seasons_payload(s)
    rain2 = stratus.load_parquet_from_blob(
        f"{h.PROC}/swalim/rainfall_adm2_monthly.parquet", stage=STAGE
    )
    spi_d = stratus.load_parquet_from_blob(
        f"{h.PROC}/swalim/spi3_district_monthly.parquet", stage=STAGE
    )
    cdi_d = stratus.load_parquet_from_blob(
        f"{h.PROC}/swalim/cdi_district_monthly.parquet", stage=STAGE
    )
    ipc = stratus.load_parquet_from_blob(f"{h.PROC}/ipc/ipc_national.parquet", stage=STAGE)
    few = stratus.load_parquet_from_blob(
        f"{h.PROC}/fewsnet/fewsnet_current_shares.parquet", stage=STAGE
    )
    data = {
        "built": dt.date.today().isoformat(),
        "seasonality": seasonality(rain),
        "seasons": seasons,
        "common": {k: common_driest(v) for k, v in seasons.items()},
        "rain_range": [int(rain.year.min()), int(rain[rain.month == 12].year.max())],
        "districts": district_payload(rain2),
        "counts": district_counts(rain2, spi_d, cdi_d),
        "ipc": ipc_payload(ipc),
        "fewsnet": fewsnet_payload(few),
    }
    if SITE.exists():
        shutil.rmtree(SITE)
    shutil.copytree(PAGES, SITE)
    plotly_asset(SITE / "assets")
    page = SITE / "drought-history" / "index.html"
    page.write_text(
        page.read_text(encoding="utf8").replace("__DATA__", json.dumps(data)), encoding="utf8"
    )
    print(json.dumps(data["common"]), "\nbuilt", SITE)


if __name__ == "__main__":
    main()
