"""Public Amazon and Zalando listing snapshots with hand-labeled attributes."""

import csv
from pathlib import Path

from .matcher import Product

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
ZALANDO_CATALOG = DATA_DIR / "zalando_women.csv"
AMAZON_CATALOG = DATA_DIR / "amazon_women.csv"
OWN_SAMPLE = DATA_DIR / "own_catalog.csv"
RIVAL_SAMPLE = DATA_DIR / "competitor_catalog.csv"


def retail_records() -> dict[str, dict[str, str]]:
    records = {}
    for path in (ZALANDO_CATALOG, AMAZON_CATALOG):
        with path.open(encoding="utf-8", newline="") as catalog:
            for row in csv.DictReader(catalog):
                records[row["sku"]] = row
    return records


def retail_attributes(records: dict[str, dict[str, str]]) -> dict[str, Product]:
    labels = {}
    for row in records.values():
        jeans = row["category"] == "Jeans"
        labels[row["title"]] = Product(
            brand=row["brand"],
            family=row["family"],
            variant=row["variant"] or None,
            pack_count=1,
            size_per_pack=int(row["size_ml"]) if row["size_ml"] else None,
            unit="pair" if jeans else "ml",
            waist_inches=int(row["waist_inches"]) if row["waist_inches"] else None,
            inseam_inches=int(row["inseam_inches"]) if row["inseam_inches"] else None,
        )
    return labels
