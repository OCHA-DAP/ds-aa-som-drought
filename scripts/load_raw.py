"""Download raw drought monitoring and food security data for Somalia to the dev blob.

    uv run scripts/load_raw.py                    # everything
    uv run scripts/load_raw.py --products cdi     # one SWALIM product (plus the other sources)
    uv run scripts/load_raw.py --only foodsec     # only IPC and FEWS NET
    uv run scripts/load_raw.py --test             # only the last 2 SWALIM months of each product

SWALIM reruns skip months already on blob (except the latest ones, which SWALIM may revise).
FAO ASIS, IPC and FEWS NET are stored under the download date on every run.
"""

import argparse

from som_drought.constants import SWALIM_PRODUCTS
from som_drought.foodsec import load_fewsnet, load_ipc
from som_drought.raw import load_fao_asis, load_swalim, swalim_months


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--products", nargs="*", default=SWALIM_PRODUCTS)
    p.add_argument("--refresh-last", type=int, default=2)
    p.add_argument("--test", action="store_true", help="last 2 SWALIM months only")
    p.add_argument("--only", choices=["swalim", "asis", "foodsec"], default=None)
    a = p.parse_args()

    if a.only in (None, "swalim"):
        for product in a.products:
            months = swalim_months(product)
            if a.test:
                months = months[-2:]
            done = load_swalim(product, refresh_last=a.refresh_last, months=months)
            print(product, done, flush=True)
    if a.only in (None, "asis"):
        for name in load_fao_asis():
            print("uploaded", name)
    if a.only in (None, "foodsec"):
        for name in load_ipc():
            print("uploaded", name)
        print("uploaded", load_fewsnet())


if __name__ == "__main__":
    main()
