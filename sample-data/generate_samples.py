"""Generate sample .xlsx and .csv inventory and sales files in sample-data/."""
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.excel_utils import INVENTORY_COLUMNS, build_csv_bytes, build_xlsx_bytes

SAMPLE_DIR = Path(__file__).resolve().parent

INVENTORY_ROWS = [
    {
        "sku": "BB-JKT-210",
        "name": "Merino Bandhgala Jacket — Midnight Blue",
        "category": "Blazers",
        "warehouse": "Delhi South",
        "unit_price": 11490,
        "stock": 28,
        "reorder_threshold": 15,
    },
    {
        "sku": "BB-SHT-314",
        "name": "Supima Cotton Formal Shirt — Ice Blue",
        "category": "Shirts",
        "warehouse": "Bengaluru DC",
        "unit_price": 3290,
        "stock": 64,
        "reorder_threshold": 15,
    },
    {
        "sku": "BB-CHN-412",
        "name": "Stretch Slim Chinos — Charcoal",
        "category": "Chinos",
        "warehouse": "Mumbai West",
        "unit_price": 3690,
        "stock": 12,
        "reorder_threshold": 15,
    },
    {
        "sku": "BB-SUT-099",
        "name": "Wedding Ceremonial 3-Piece Suit — Onyx",
        "category": "Suits",
        "warehouse": "Gurugram Hub",
        "unit_price": 24990,
        "stock": 7,
        "reorder_threshold": 15,
    },
]

SALES_ROWS = [
    {
        "order_ref": "ORD-BB-4901",
        "sku": "BB-BLZ-042",
        "quantity": 4,
        "unit_price": 12990,
        "total_amount": 51960,
        "channel": "D2C Web",
        "warehouse": "Gurugram Hub",
        "quarter": "Q4",
        "sold_at": "2026-12-10T10:30:00Z",
    },
    {
        "order_ref": "ORD-BB-4902",
        "sku": "BB-SHT-205",
        "quantity": 10,
        "unit_price": 2990,
        "total_amount": 29900,
        "channel": "D2C App",
        "warehouse": "Bengaluru DC",
        "quarter": "Q4",
        "sold_at": "2026-12-11T14:15:00Z",
    },
]


def main():
    xlsx_bytes = build_xlsx_bytes(INVENTORY_ROWS, INVENTORY_COLUMNS, sheet_name="Blackberrys_Catalog")
    (SAMPLE_DIR / "blackberrys_inventory_sample.xlsx").write_bytes(xlsx_bytes)

    csv_bytes = build_csv_bytes(INVENTORY_ROWS, INVENTORY_COLUMNS)
    (SAMPLE_DIR / "blackberrys_restock_batch.csv").write_bytes(csv_bytes)

    sales_csv_bytes = build_csv_bytes(
        SALES_ROWS,
        ["order_ref", "sku", "quantity", "unit_price", "total_amount", "channel", "warehouse", "quarter", "sold_at"],
    )
    (SAMPLE_DIR / "blackberrys_sales_q4.csv").write_bytes(sales_csv_bytes)
    print("Generated sample-data files successfully.")


if __name__ == "__main__":
    main()
