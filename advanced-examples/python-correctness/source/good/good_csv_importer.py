from pathlib import Path
from typing import TypedDict


class ProductRow(TypedDict):
    sku: str
    quantity: int
    active: bool


def collect_rows(
    rows: list[ProductRow], pending: list[ProductRow] | None = None,
) -> list[ProductRow]:
    collected = [] if pending is None else list(pending)
    return collected + [row for row in rows if row["active"]]


def parse_quantity(value: str) -> int:
    try:
        quantity = int(value)
    except ValueError as error:
        raise ValueError(f"invalid quantity: {value}") from error
    if quantity < 0:
        raise ValueError("quantity must be non-negative")
    return quantity


def import_csv(source: Path, delimiter: str) -> list[ProductRow]:
    if not source.exists():
        raise FileNotFoundError(source)

    imported: list[ProductRow] = []
    with source.open(encoding="utf-8") as stream:
        for line in stream:
            sku, raw_quantity, raw_active = line.rstrip().split(delimiter)
            imported.append({
                "sku": sku,
                "quantity": parse_quantity(raw_quantity),
                "active": raw_active == "1",
            })
    return collect_rows(imported)


def active_skus(source: Path) -> list[str]:
    return [row["sku"] for row in import_csv(source, ",")]