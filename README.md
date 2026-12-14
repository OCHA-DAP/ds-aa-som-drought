# ds-aa-som-drought

Somalia drought anticipatory action: data and analysis for drought monitoring and triggers.

## Setup

```
uv sync
```

Blob access uses `ocha-stratus` and needs `DSCI_AZ_BLOB_DEV_SAS` and `DSCI_AZ_BLOB_DEV_SAS_WRITE`
in the environment.

## Raw data

`uv run scripts/load_raw.py` downloads, untouched, to the dev blob (`projects` container):

| Source | What | Blob prefix |
|---|---|---|
| FAO SWALIM Somalia Drought Monitor ([cdi.faoswalim.org](https://cdi.faoswalim.org/)) | Monthly CDI and SPI-3 GeoTIFFs, district statistics (CSV, 74 districts with p-codes), national monthly series (JSON) | `ds-aa-som-drought/raw/swalim/{cdi,spi3}/` |
| FAO GIEWS ASIS ([Somalia page](https://www.fao.org/giews/earthobservation/country/index.jsp?code=SOM&type=11)) | ASI (cropland, Gu season dekadal; both seasons annual) and VHI by region (CSV) | `ds-aa-som-drought/raw/fao_asis/{download date}/` |

Notes
- SWALIM months come from its GeoServer capabilities (`swalim_drought:{product}_{YYYY}_{MM}`).
  The latest two months are re-downloaded on every run because SWALIM marks the current month
  preliminary until the final CHIRPS release.
- SWALIM's CDI scale: above 1.0 normal, 0.8 to 1.0 mild, 0.6 to 0.8 moderate, 0.4 to 0.6 severe,
  below 0.4 extreme.
- FAO overwrites the ASIS files in place, so each download is kept under its date.
- The ASIS dekadal ASI covers cropland only, the first season only, and 14 of the 18 regions
  (no Bakool, Bari, Nugaal or Sool). Region codes are FAO GAUL codes, not p-codes.
