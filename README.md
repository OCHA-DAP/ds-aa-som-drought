# ds-aa-som-drought

Somalia drought anticipatory action: data and analysis for drought monitoring and triggers.

**Site:** <https://ocha-dap.github.io/ds-aa-som-drought/>

## Setup

```
uv sync
```

Blob access uses `ocha-stratus` and needs `DSCI_AZ_BLOB_DEV_SAS` and `DSCI_AZ_BLOB_DEV_SAS_WRITE`
in the environment. The IPC loader needs `IPC_API_KEY` (a free per-user key from the IPC).

## Raw data

`uv run scripts/load_raw.py` downloads, untouched, to the dev blob (`projects` container):

| Source | What | Blob prefix |
|---|---|---|
| FAO SWALIM Somalia Drought Monitor ([cdi.faoswalim.org](https://cdi.faoswalim.org/)) | Monthly CDI, SPI-3 and CHIRPS rainfall GeoTIFFs; district statistics for CDI and SPI-3 (CSV, 74 districts with p-codes); national monthly series (JSON) | `ds-aa-som-drought/raw/swalim/{cdi,spi3,rainfall}/` |
| FAO GIEWS ASIS ([Somalia page](https://www.fao.org/giews/earthobservation/country/index.jsp?code=SOM&type=11)) | ASI (cropland, Gu season dekadal; both seasons annual) and VHI by region (CSV) | `ds-aa-som-drought/raw/fao_asis/{download date}/` |
| IPC API ([api.ipcinfo.org](https://api.ipcinfo.org/)) | Acute food insecurity population by area and phase, one file per year from 2017, plus the analysis list (JSON) | `ds-aa-som-drought/raw/ipc/{download date}/` |
| FEWS NET Data Warehouse ([fdw.fews.net](https://fdw.fews.net/)) | IPC-compatible classifications for Somalia, every round, unit and scenario (CSV) | `ds-aa-som-drought/raw/fewsnet/{download date}/` |

Notes
- SWALIM months come from its GeoServer capabilities (`swalim_drought:{product}_{YYYY}_{MM}`).
  The latest two months are re-downloaded on every run because SWALIM marks the current month
  preliminary until the final CHIRPS release. SWALIM publishes no district statistics for rainfall.
- SWALIM's CDI scale: above 1.0 normal, 0.8 to 1.0 mild, 0.6 to 0.8 moderate, 0.4 to 0.6 severe,
  below 0.4 extreme.
- FAO, IPC and FEWS NET revise or overwrite their files, so each download is kept under its date.
- The ASIS dekadal ASI covers cropland only, the first season only, and 14 of the 18 regions
  (no Bakool, Bari, Nugaal or Sool). Region codes are FAO GAUL codes, not p-codes. The annual
  summary has a national value for the first season (Gu) only.
- The IPC API is asked one year at a time: without a year range it returns 2021 onward only.
- IPC and FEWS NET are separate analyses: FEWS NET is IPC-compatible but can differ from the IPC.

## Processed data and the page

`uv run scripts/build_history.py` computes, to `ds-aa-som-drought/processed/`:
- `swalim/rainfall_adm1_monthly.parquet`: monthly rainfall per region (COD admin 1) and for Somalia
- `swalim/{cdi,spi3}_district_monthly.parquet`: the district statistics in one table
- `history/season_indicators.parquet`: one row per Gu (March-May) and Deyr (October-December) season

`uv run scripts/build_site.py` builds the Pages site into `_site/` from those tables:
`pages/index.html` (landing page) and `pages/drought-history/index.html` (seasonality and driest seasons).

## Pages site

Served by GitHub Actions (`.github/workflows/pages.yml`, workflow mode, no `gh-pages` branch). On every push to
`main` that touches `pages/`, `src/` or `scripts/build_site.py`, or on a manual run, the workflow reads the processed
tables from the dev blob (read-only SAS) and deploys `_site/`. To update the numbers after new data, run
`scripts/load_raw.py` and `scripts/build_history.py`, then run the workflow.
