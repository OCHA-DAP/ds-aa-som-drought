"""Build the processed tables for the seasonality and driest-seasons page.

uv run scripts/build_history.py            # recompute everything from raw
uv run scripts/build_history.py --cached   # reuse processed tables already on blob
"""

import argparse

import ocha_stratus as stratus

from som_drought import history as h
from som_drought.constants import STAGE


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--cached", action="store_true")
    a = p.parse_args()
    if a.cached:
        rain = stratus.load_parquet_from_blob(
            f"{h.PROC}/swalim/rainfall_adm1_monthly.parquet", stage=STAGE
        )
        spi = stratus.load_parquet_from_blob(
            f"{h.PROC}/swalim/spi3_district_monthly.parquet", stage=STAGE
        )
    else:
        rain = h.rainfall_adm1_monthly()
        spi = h.swalim_district_monthly("spi3")
        h.swalim_district_monthly("cdi")
    seasons = h.season_indicators(rain, spi)
    cdi = stratus.load_parquet_from_blob(
        f"{h.PROC}/swalim/cdi_district_monthly.parquet", stage=STAGE
    )
    h.coast_season_indicators(rain, spi, cdi)
    h.ipc_national()
    h.fewsnet_current_shares()
    print(rain.groupby("pcode").size().describe())
    print(seasons.tail(8).to_string())


if __name__ == "__main__":
    main()
