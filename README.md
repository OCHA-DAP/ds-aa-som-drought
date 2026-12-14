# Somalia drought anticipatory action

Data and analysis for drought monitoring and anticipatory action triggers in Somalia, by the
OCHA Centre for Humanitarian Data.

**Site:** <https://ocha-dap.github.io/ds-aa-som-drought/>

The site shows when the Gu (March-May) and Deyr (October-December) rains fall in each region and
district, which seasons were driest in four drought indicators, and how IPC and FEWS NET food
insecurity changed over time.

---

## Contents

- [Quick start](#quick-start)
- [Data sources](#data-sources)
- [Processed tables](#processed-tables)
- [Pages site](#pages-site)
- [Repository layout](#repository-layout)
- [Notes on the data](#notes-on-the-data)

## Quick start

```bash
uv sync                              # install
uv run scripts/load_raw.py           # 1. download raw data to the dev blob
uv run scripts/build_history.py      # 2. build the processed tables
uv run scripts/build_site.py         # 3. build the site into _site/
```

| Variable | Needed for |
|---|---|
| `DSCI_AZ_BLOB_DEV_SAS` | reading the dev blob (all steps) |
| `DSCI_AZ_BLOB_DEV_SAS_WRITE` | writing to the dev blob (steps 1 and 2) |
| `IPC_API_KEY` | the IPC loader in step 1 (a free per-user key from the IPC) |

Useful options:

```bash
uv run scripts/load_raw.py --only foodsec      # IPC and FEWS NET only
uv run scripts/load_raw.py --products cdi      # one SWALIM product
uv run scripts/load_raw.py --test              # last 2 SWALIM months only
uv run scripts/build_history.py --cached       # reuse regional rainfall and district tables already on blob
```

## Data sources

Raw files are stored untouched on the dev blob (`projects` container) under `ds-aa-som-drought/raw/`.

| Source | What | Period | Blob folder |
|---|---|---|---|
| [FAO SWALIM Somalia Drought Monitor](https://cdi.faoswalim.org/) | Monthly CDI, SPI-3 and CHIRPS rainfall (GeoTIFF); district statistics for CDI and SPI-3 (CSV, 74 districts); national monthly series (JSON) | CDI from 2002, SPI-3 from 2003, rainfall from 2001 | `swalim/{cdi,spi3,rainfall}/` |
| [FAO GIEWS ASIS](https://www.fao.org/giews/earthobservation/country/index.jsp?code=SOM&type=11) | Agricultural Stress Index and Vegetation Health Index by region (CSV) | from 1984 | `fao_asis/{download date}/` |
| [IPC API](https://api.ipcinfo.org/) | Acute food insecurity population by area and phase, one file per year, plus the analysis list (JSON) | from 2017 | `ipc/{download date}/` |
| [FEWS NET Data Warehouse](https://fdw.fews.net/) | IPC-compatible classifications, every round, unit and scenario (CSV) | from 2011 | `fewsnet/{download date}/` |

SWALIM reruns skip months already on blob, except the latest two. FAO ASIS, IPC and FEWS NET are
stored under the download date on every run.

## Processed tables

`scripts/build_history.py` writes to `ds-aa-som-drought/processed/`:

| Table | Contents |
|---|---|
| `swalim/rainfall_adm1_monthly.parquet` | Monthly rainfall per region (COD admin 1) and for Somalia |
| `swalim/rainfall_adm2_monthly.parquet` | Monthly rainfall per district (COD admin 2) |
| `swalim/{cdi,spi3}_district_monthly.parquet` | SWALIM district statistics in one table |
| `history/season_indicators.parquet` | One row per Gu and Deyr season: rainfall, SPI-3, CDI, ASI |
| `ipc/ipc_national.parquet` | National IPC population by phase, per analysis and period |
| `fewsnet/fewsnet_current_shares.parquet` | Share of FEWS NET areas in Phase 3+ and 4+, per round |

Seasons: Gu March-May, Deyr October-December. SPI-3 and CDI are read at the end of each season
(May, December), so SPI-3 covers exactly the season's three months.

## Pages site

The site is built and deployed by GitHub Actions (`.github/workflows/pages.yml`, workflow mode, no
`gh-pages` branch). It runs on every push to `main` that touches `pages/`, `src/` or
`scripts/build_site.py`, and on a manual run. It reads the processed tables from the dev blob with
the read-only secret.

To update the numbers after new data:

1. Run `scripts/load_raw.py` and `scripts/build_history.py` locally.
2. Run the **Pages** workflow from the Actions tab.

| Page | Source |
|---|---|
| `/` landing page | `pages/index.html` |
| `/drought-history/` seasonality, driest seasons, food insecurity | `pages/drought-history/index.html` |

`scripts/build_site.py` builds the page data into the HTML and bundles the Plotly library in
`_site/assets/`, so the page needs no CDN.

## Repository layout

```
src/som_drought/
  constants.py     source URLs, blob prefix, products
  raw.py           SWALIM and FAO ASIS downloads
  foodsec.py       IPC and FEWS NET downloads
  history.py       regional and district rainfall, season indicators, IPC and FEWS NET tables
scripts/
  load_raw.py      step 1: raw data to blob
  build_history.py step 2: processed tables
  build_site.py    step 3: site into _site/
pages/             site templates
```

## Notes on the data

- **SWALIM** lists its months in its GeoServer capabilities (`swalim_drought:{product}_{YYYY}_{MM}`).
  It marks the current month preliminary until the final CHIRPS release, so the latest two months
  are re-downloaded on every run. SWALIM publishes no district statistics for rainfall; the
  regional and district rainfall tables are computed from its rasters.
- **CDI scale (SWALIM):** above 1.0 normal, 0.8 to 1.0 mild, 0.6 to 0.8 moderate, 0.4 to 0.6
  severe, below 0.4 extreme.
- **ASI** covers cropland only. The dekadal file covers the first season and 14 of the 18 regions
  (no Bakool, Bari, Nugaal or Sool), with FAO GAUL codes rather than p-codes. The annual summary
  has a national value for the first season (Gu) only.
- **IPC** is asked one year at a time: without a year range the API returns 2021 onward only.
- **FEWS NET** is IPC-compatible but is a separate analysis and can differ from the IPC.
