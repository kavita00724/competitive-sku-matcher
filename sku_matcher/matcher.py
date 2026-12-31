"""CSV validation, deterministic product matching, and pricing calculations."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator

MAX_ROWS = 200
MAX_FILE_BYTES = 256_000


class CatalogError(ValueError):
    """The input catalog cannot be analyzed."""


class Product(BaseModel):
    """Attributes explicitly supported by the listing title."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    brand: str | None
    family: str | None
    variant: str | None
    pack_count: int | None
    size_per_pack: float | None
    unit: str | None
    waist_inches: int | None
    inseam_inches: int | None

    @model_validator(mode="after")
    def check_measurement(self) -> Product:
        if self.unit not in {None, "ml", "l", "g", "kg", "pair"}:
            raise ValueError("Unsupported measurement unit")
        if self.pack_count is not None and not 1 <= self.pack_count <= 10_000:
            raise ValueError("Invalid pack count")
        if self.size_per_pack is not None and not 0 < self.size_per_pack <= 1_000_000:
            raise ValueError("Invalid pack size")
        for dimension in (self.waist_inches, self.inseam_inches):
            if dimension is not None and not 1 <= dimension <= 100:
                raise ValueError("Invalid jeans measurement")
        return self

    def measure(self) -> tuple[str, Decimal, int] | None:
        if self.unit == "pair" and self.pack_count == 1:
            return "pair", Decimal(1), 1
        if self.unit is None or self.size_per_pack is None or self.pack_count is None:
            return None
        base_unit = {"l": "ml", "kg": "g"}.get(self.unit, self.unit)
        multiplier = 1000 if self.unit in {"l", "kg"} else 1
        return base_unit, Decimal(str(self.size_per_pack)) * multiplier, self.pack_count


@dataclass(frozen=True)
class Listing:
    sku: str
    title: str
    price: Decimal
    currency: str
    cost: Decimal | None = None


def money(value: str, field: str) -> Decimal:
    if not re.fullmatch(r"\d{1,9}(?:\.\d{1,4})?", value):
        raise CatalogError(
            f"{field} must be a non-negative decimal with up to four decimal places."
        )
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise CatalogError(f"Invalid {field}.") from exc
    if field == "price" and amount == 0:
        raise CatalogError("Price must be greater than zero.")
    return amount


def read_catalog(raw: bytes, *, own: bool) -> list[Listing]:
    if len(raw) > MAX_FILE_BYTES:
        raise CatalogError(f"CSV exceeds {MAX_FILE_BYTES:,} bytes.")
    try:
        reader = csv.DictReader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        columns = reader.fieldnames or []
        if len(set(columns)) != len(columns) or not {
            "sku",
            "title",
            "price",
            "currency",
        } <= set(columns):
            raise CatalogError(
                "Use unique column names and include sku, title, price, and currency."
            )
        listings = []
        seen = set()
        for row in reader:
            try:
                if len(listings) >= MAX_ROWS:
                    raise CatalogError(f"Use at most {MAX_ROWS} listings per catalog.")
                if None in row or any(value is None for value in row.values()):
                    raise CatalogError(
                        "Row has a different number of fields than the header."
                    )
                sku, title, price, currency = (
                    row[field].strip()
                    for field in ("sku", "title", "price", "currency")
                )
                if not sku or not title or len(sku) > 80 or len(title) > 300:
                    raise CatalogError(
                        "Use a SKU of 1–80 characters and a title of 1–300 characters."
                    )
                if sku in seen:
                    raise CatalogError(f"Duplicate SKU {sku}.")
                if not re.fullmatch(r"[A-Z]{3}", currency):
                    raise CatalogError(
                        "Currency must be a three-letter uppercase code, such as EUR."
                    )
                cost = row.get("cost", "").strip() if own else ""
                listings.append(
                    Listing(
                        sku,
                        title,
                        money(price, "price"),
                        currency,
                        money(cost, "cost") if cost else None,
                    )
                )
                seen.add(sku)
            except CatalogError as exc:
                raise CatalogError(f"Line {reader.line_num}: {exc}") from exc
    except (UnicodeDecodeError, csv.Error) as exc:
        raise CatalogError("Upload a valid comma-separated UTF-8 file.") from exc
    if not listings:
        raise CatalogError("Add at least one listing.")
    return listings


def normalize(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", value or "").casefold()
    return " ".join(re.findall(r"\w+", text))


class Status(StrEnum):
    EXACT = "Exact match"
    COMPARABLE = "Comparable pack"
    REVIEW = "Manual review"
    NONE = "No match"


def classify(left: Product, right: Product) -> tuple[Status, str]:
    identities = [
        (normalize(getattr(left, key)), normalize(getattr(right, key)))
        for key in ("brand", "family", "variant")
    ]
    if any(a and b and a != b for a, b in identities):
        return Status.NONE, "Product identity differs."
    if not any(a and a == b for a, b in identities[:2]):
        return Status.NONE, "No shared brand or product family."
    if any(not a or not b for a, b in identities):
        return Status.REVIEW, "Brand, product family, or variant is missing."
    if "pair" in {left.unit, right.unit}:
        if left.unit != right.unit:
            return Status.REVIEW, "Item type is unconfirmed or differs."
        left_size = (left.waist_inches, left.inseam_inches)
        right_size = (right.waist_inches, right.inseam_inches)
        if any(
            a is not None and b is not None and a != b
            for a, b in zip(left_size, right_size)
        ):
            return Status.NONE, "Waist or inseam differs."
        if None in left_size or None in right_size:
            return Status.REVIEW, "Waist or inseam is missing."
        if left.pack_count != 1 or right.pack_count != 1:
            return Status.REVIEW, "Single-pair quantity is unconfirmed."
        return Status.EXACT, "Same jeans style, wash, waist, and inseam."
    left_measure, right_measure = left.measure(), right.measure()
    if left_measure is None or right_measure is None:
        return Status.REVIEW, "Pack count, size, or unit is missing."
    if left_measure[0] != right_measure[0]:
        return Status.REVIEW, "The listings use different measurement types."
    if left_measure == right_measure:
        return Status.EXACT, "Same product, variant, and pack configuration."
    return (
        Status.COMPARABLE,
        "Same product and variant, with a different pack configuration.",
    )


def pricing(
    own: Listing,
    rival: Listing,
    left: Product,
    right: Product,
    target: Decimal,
) -> dict:
    own_measure, rival_measure = left.measure(), right.measure()
    assert own_measure and rival_measure and own_measure[0] == rival_measure[0]
    own_size = own_measure[1] * own_measure[2]
    rival_size = rival_measure[1] * rival_measure[2]
    scale = 1 if own_measure[0] == "pair" else 100
    own_normalized = own.price * scale / own_size
    rival_normalized = rival.price * scale / rival_size
    parity = rival.price * own_size / rival_size
    current_margin = (
        (own.price - own.cost) / own.price * 100 if own.cost is not None else None
    )
    parity_margin = (parity - own.cost) / parity * 100 if own.cost is not None else None
    if own.cost is None:
        risk = "Cost missing"
    elif parity < own.cost:
        risk = "Below cost"
    elif parity_margin < target:
        risk = "Below target"
    else:
        risk = "At or above target"
    return {
        "Basis": f"{scale} {own_measure[0]}",
        "Own per basis": round(own_normalized, 4),
        "Competitor per basis": round(rival_normalized, 4),
        "Competitor gap %": round((rival_normalized / own_normalized - 1) * 100, 2),
        "Own price at parity": round(parity, 4),
        "Current margin %": round(current_margin, 2)
        if current_margin is not None
        else None,
        "Margin at parity %": round(parity_margin, 2)
        if parity_margin is not None
        else None,
        "Margin risk": risk,
    }


def analyze(
    own: list[Listing],
    rivals: list[Listing],
    attributes: dict[str, Product],
    target: Decimal,
) -> list[dict]:
    if len({listing.currency for listing in own + rivals}) != 1:
        raise CatalogError("Use one shared currency across both catalogs.")
    results = []
    for item in own:
        found = False
        for rival in rivals:
            left, right = attributes[item.title], attributes[rival.title]
            status, reason = classify(left, right)
            if status == Status.NONE:
                continue
            found = True
            row = {
                "Own SKU": item.sku,
                "Own listing": item.title,
                "Own price": item.price,
                "Competitor SKU": rival.sku,
                "Competitor listing": rival.title,
                "Competitor price": rival.price,
                "Currency": item.currency,
                "Status": status.value,
                "Reason": reason,
            }
            if status in {Status.EXACT, Status.COMPARABLE}:
                row.update(pricing(item, rival, left, right, target))
            results.append(row)
        if not found:
            results.append(
                {
                    "Own SKU": item.sku,
                    "Own listing": item.title,
                    "Own price": item.price,
                    "Currency": item.currency,
                    "Status": Status.NONE.value,
                    "Reason": "No competitor listing shares a supported product identity.",
                }
            )
    return results


def export_csv(rows: list[dict]) -> str:
    """Prefix formula-like text to keep spreadsheet applications from executing it."""
    if not rows:
        return ""
    output = io.StringIO(newline="")
    columns = list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.DictWriter(output, fieldnames=columns)
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                key: "'" + value
                if isinstance(value, str)
                and (
                    value.lstrip().startswith(("=", "+", "-", "@"))
                    or value.startswith(("\t", "\r", "\n"))
                )
                else value
                for key, value in row.items()
            }
        )
    return output.getvalue()
