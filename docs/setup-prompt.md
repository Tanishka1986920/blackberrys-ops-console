# Phase 4 — Reusable Setup Prompt & Automated Workflow

This document defines the repeatable prompt and automated CLI workflow used to bootstrap **both**:
1. A **Base E-Commerce Admin & Shopify-compatible catalog** from a brand URL and spreadsheet upload.
2. An **Agentic JSON version** of that catalog (`/.well-known/agent-catalog.json`, `/api/agent/v1/*`, and MCP server configuration).

---

## 1. Reusable LLM Setup Prompt

Copy and reuse this prompt with any coding agent or LLM when onboarding a new D2C brand:

```text
You are setting up an Agentic E-Commerce Admin & Inventory System for a D2C brand.

Inputs:
- Brand Name: {{BRAND_NAME}} (e.g., Blackberrys)
- Brand URL: {{BRAND_URL}} (e.g., https://blackberrys.com)
- Backend API Base URL: {{BACKEND_URL}} (e.g., http://127.0.0.1:5000)
- Catalog Upload File: {{CATALOG_FILE}} (.xlsx or .csv containing sku, name, category, warehouse, unit_price, stock)

Tasks:
1. Parse {{CATALOG_FILE}} (or seed the brand catalog from {{BRAND_URL}}) and load all SKUs, categories, warehouses, INR/USD unit prices, and reorder thresholds into the relational `products` database table.
2. Generate the Base E-Commerce Admin & Shopify Setup Bundle (`base_ecommerce_site.json`):
   - Map each SKU to a Shopify Admin Product & Variant payload (`title`, `vendor`, `product_type`, `variants[0].sku`, `price`, `inventory_quantity`).
   - Expose the Admin-only CRUD UI, Excel upload/export endpoints, and Human RBAC roles (`admin`, `inventory_manager`, `analyst`).
3. Generate the Agentic JSON Site (`agentic_json_site.json`):
   - Publish discovery metadata at `/.well-known/agent-catalog.json`.
   - Serve authenticated JSON endpoints at `/api/agent/v1/catalog`, `/api/agent/v1/inventory`, `/api/agent/v1/sales`, and `/api/agent/v1/schema`.
   - Bind Agent API Key login (`/api/agent/auth/login`) and the 9-tool MCP Server (`mcp-server/server.py`) with strict tool-level RBAC.
```

---

## 2. Automated Setup Script (`scripts/setup_brand_site.py`)

Run the reproducible CLI script directly to ingest a `.xlsx`/`.csv` catalog and generate both JSON bundles:

```bash
python scripts/setup_brand_site.py \
  --brand-name "Blackberrys" \
  --brand-url "https://blackberrys.com" \
  --backend-url "http://127.0.0.1:5000" \
  --catalog-file "sample-data/blackberrys_inventory_sample.xlsx" \
  --output-dir "generated_sites/blackberrys"
```

### Generated Artifacts
- `generated_sites/blackberrys/base_ecommerce_site.json` — Shopify Admin product payloads, warehouse summaries, and admin console config.
- `generated_sites/blackberrys/agentic_json_site.json` — Agent discovery manifest, JSON endpoints, and MCP client endpoints.

You can also trigger this workflow directly inside the web UI under the **MCP & Setup** tab (`POST /api/setup/generate`).
