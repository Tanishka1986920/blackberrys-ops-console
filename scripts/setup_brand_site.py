"""
Automated Phase 4 Setup Workflow:
Takes a D2C brand URL, backend URL, and optional CSV/XLSX catalog file,
seeds/uploads the database, and generates:
  1. Base e-commerce / Shopify Admin setup bundle
  2. Agentic JSON site manifest and endpoints
"""
import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app import create_app
from backend.excel_utils import parse_tabular_upload
from backend.models import Product, db
from backend.routes.setup_routes import generate_dual_site_bundle


def run_setup(brand_name: str, brand_url: str, backend_url: str, catalog_file: str | None, output_dir: str) -> Path:
    app = create_app()
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    with app.app_context():
        if catalog_file:
            file_path = Path(catalog_file)
            rows, _ = parse_tabular_upload(file_path.name, file_path.read_bytes())
            for row in rows:
                sku = str(row.get("sku") or "").strip().upper()
                if not sku:
                    continue
                existing = Product.query.filter_by(sku=sku).first()
                if existing:
                    existing.stock = int(float(row.get("stock") or existing.stock))
                    existing.unit_price = int(float(row.get("unit_price") or existing.unit_price))
                else:
                    db.session.add(
                        Product(
                            sku=sku,
                            name=str(row.get("name") or f"{brand_name} {sku}"),
                            category=str(row.get("category") or "Apparel"),
                            warehouse=str(row.get("warehouse") or "Gurugram Hub"),
                            unit_price=int(float(row.get("unit_price") or 2990)),
                            stock=int(float(row.get("stock") or 25)),
                            brand=brand_name,
                        )
                    )
            db.session.commit()

        products = Product.query.order_by(Product.id.asc()).all()
        bundle = generate_dual_site_bundle(brand_name, brand_url, products, backend_url)

    (out_path / "base_ecommerce_site.json").write_text(
        json.dumps(bundle["base_ecommerce_site"], indent=2), encoding="utf-8"
    )
    (out_path / "agentic_json_site.json").write_text(
        json.dumps(bundle["agentic_json_site"], indent=2), encoding="utf-8"
    )
    return out_path


def main():
    parser = argparse.ArgumentParser(description="Generate Base E-Commerce + Agentic JSON site bundles.")
    parser.add_argument("--brand-name", default="Blackberrys")
    parser.add_argument("--brand-url", default="https://blackberrys.com")
    parser.add_argument("--backend-url", default="http://127.0.0.1:5000")
    parser.add_argument("--catalog-file", default=None, help="Optional .xlsx or .csv file to ingest")
    parser.add_argument("--output-dir", default="generated_sites/blackberrys")
    args = parser.parse_args()

    out = run_setup(args.brand_name, args.brand_url, args.backend_url, args.catalog_file, args.output_dir)
    print(f"Generated Base E-Commerce and Agentic JSON site artifacts in: {out.resolve()}")


if __name__ == "__main__":
    main()
