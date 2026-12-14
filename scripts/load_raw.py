"""Download raw SWALIM and FAO ASIS data for Somalia to the dev blob.

    uv run scripts/load_raw.py                    # all SWALIM products in constants + FAO ASIS
    uv run scripts/load_raw.py --products cdi     # one SWALIM product
    uv run scripts/load_raw.py --test             # only the last 2 months of each product

Reruns skip months already on blob (except the latest ones, which SWALIM may revise).
"""

import argparse

from som_drought.constants import SWALIM_PRODUCTS
from som_drought.raw import load_fao_asis, load_swalim, swalim_months


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--products", nargs="*", default=SWALIM_PRODUCTS)
    p.add_argument("--refresh-last", type=int, default=2)
    p.add_argument("--test", action="store_true", help="last 2 months only")
    p.add_argument("--skip-asis", action="store_true")
    a = p.parse_args()

    for product in a.products:
        months = swalim_months(product)
        if a.test:
            months = months[-2:]
        print(product, load_swalim(product, refresh_last=a.refresh_last, months=months), flush=True)
    if not a.skip_asis:
        for name in load_fao_asis():
            print("uploaded", name)


if __name__ == "__main__":
    main()
