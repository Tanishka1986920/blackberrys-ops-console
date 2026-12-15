# Blackberrys Ops Console — Agentic E-Commerce Admin & Inventory Management System

An admin-first, prompt-ready, and MCP-connected E-Commerce Inventory Management System built for the **Blackberrys** D2C catalog. It combines a human Operations Console (CRUD, `.xlsx`/`.csv` workflows, RBAC), a **Prompt-to-DB** command & dashboard engine, an authenticated **Agentic JSON** layer, and a dual-transport **Model Context Protocol (MCP)** server.

---

## Tech Stack
- **Frontend:** Vanilla HTML5 / CSS3 / ES6+ SPA with responsive SVG dashboards (`frontend/`)
- **Backend API:** Python 3.12, Flask, Flask-SQLAlchemy, PyJWT, bcrypt (`backend/`)
- **Database:** SQLite (local default) / PostgreSQL-ready schema (`backend/schema.sql`)
- **Excel Support:** Pure-Python `.xlsx` & `.csv` reader/writer with `openpyxl` support (`backend/excel_utils.py`)
- **MCP Server:** JSON-RPC 2.0 MCP Server supporting `stdio` and `HTTP` transports with RBAC auth middleware (`mcp-server/`)

---

## Live Deployed Links
- **Admin Web App:** https://blackberrys-ops-console.onrender.com/ *(local: `http://127.0.0.1:5000/`)*
- **Agentic Discovery Manifest:** https://blackberrys-ops-console.onrender.com/.well-known/agent-catalog.json
- **Agentic JSON Base URL:** https://blackberrys-ops-console.onrender.com/api/agent/v1
- **MCP Server HTTP JSON-RPC Endpoint:** https://blackberrys-ops-console.onrender.com/api/setup/mcp-rpc *(standalone local: `http://127.0.0.1:8001/mcp`)*

---

## Test Credentials (Ready for Evaluation)

### Human RBAC Accounts (`POST /api/auth/login`)
| Role | Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin@blackberrys.com` | `Admin@123` | Full CRUD, Excel Upload/Export, Delete SKU, Prompt CRUD & Dashboards, Setup Workflow |
| **Inventory Manager** | `manager@blackberrys.com` | `Manager@123` | Create/Update/Restock SKUs, Excel Upload/Export, Prompt CRUD & Dashboards (Delete Blocked) |
| **Analyst (Viewer)** | `analyst@blackberrys.com` | `Analyst@123` | Read-Only Inventory & Sales, CSV/XLSX Export, Read-Only Prompts & Dashboards |

### AI Agent Accounts (`POST /api/agent/auth/login` or `X-Agent-API-Key`)
| Agent ID | API Key | Role | Capabilities |
| :--- | :--- | :--- | :--- |
| `agent-ops-admin` | `bb_agent_admin_key_2026` | `agent_admin` | Full Agentic JSON + all 9 MCP tools |
| `agent-restock-bot` | `bb_agent_operator_key_2026` | `agent_operator` | Read, Create, Restock, Record Sale (Delete Blocked `403`) |
| `agent-bi-reader` | `bb_agent_reader_key_2026` | `agent_reader` | Read-Only JSON & MCP queries (Writes/Deletes Blocked `403`) |

---

## Local Setup & Run Instructions

### 1. Install Dependencies & Configure Environment
```bash
pip install -r requirements.txt
cp .env.example .env   # On Windows PowerShell: copy .env.example .env
```

### 2. Seed Database & Generate Sample Excel/CSV Files
```bash
python -m backend.seed
python sample-data/generate_samples.py
```

### 3. Start Backend + Admin Frontend (`http://127.0.0.1:5000`)
```bash
python -m backend.app
```
Open **`http://127.0.0.1:5000`** in your browser. Click any demo role card (Admin, Inventory Manager, or Analyst) in the Sign-In modal to enter immediately.

### 4. Start Standalone MCP Server (`http://127.0.0.1:8001/mcp` or `stdio`)
```bash
# HTTP JSON-RPC 2.0 transport (for remote agents / curl)
python mcp-server/server.py --transport http --port 8001

# stdio transport (for Claude Desktop / Cursor / Antigravity mcp.json)
python mcp-server/server.py --transport stdio
```

### 5. Run Automated Test Suite
```bash
pytest -v
```

---

## Example Prompts Evaluators Can Try
In the **Prompt-to-DB Command Center**:
- **Read / Filter:** `Show low stock < 15`, `Reset view`, `Show Blazers`
- **Update / Restock:** `Restock BB-BLZ-042 by 40`, `Update BB-CHN-118 price to 3690`
- **Create:** `Add SKU BB-SHT-109` or `Add SKU BB-JKT-777 Merino Nehru Jacket Blazers Delhi South price 8990 stock 30`
- **Delete (Admin only):** `Delete SKU BB-SHT-109`
- **Export / Upload:** `Export Q4 CSV`, `Download inventory xlsx`, `Upload inventory excel`
- **Dashboards:** `Show Q4 revenue by category and warehouse stock distribution`, `Show low stock risk dashboard`

---

## Sample `curl` Requests (Agentic JSON & MCP)

### 1. Discover Agentic Manifest
```bash
curl http://127.0.0.1:5000/.well-known/agent-catalog.json
```

### 2. Agent Login & Fetch Catalog JSON
```bash
curl -X POST http://127.0.0.1:5000/api/agent/auth/login \
  -H "Content-Type: application/json" \
  -d '{"agent_id":"agent-ops-admin","api_key":"bb_agent_admin_key_2026"}'

curl http://127.0.0.1:5000/api/agent/v1/catalog \
  -H "X-Agent-API-Key: bb_agent_admin_key_2026"
```

### 3. Test RBAC Block with Read-Only Agent (`403 Forbidden`)
```bash
curl -X PATCH http://127.0.0.1:5000/api/agent/v1/inventory/BB-BLZ-042 \
  -H "X-Agent-API-Key: bb_agent_reader_key_2026" \
  -H "Content-Type: application/json" \
  -d '{"delta_stock": 10}'
```

### 4. Call MCP Tool via JSON-RPC 2.0
```bash
curl -X POST http://127.0.0.1:8001/mcp \
  -H "Content-Type: application/json" \
  -H "X-Agent-API-Key: bb_agent_admin_key_2026" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"list_inventory","arguments":{"low_stock_lt":15}}}'
```

---

## Documentation
- [Architecture Diagram & Overview](docs/architecture.md) ([SVG Diagram](docs/architecture.svg))
- [Authentication & RBAC Guide](docs/auth-rbac.md)
- [Phase 4 Setup Prompt & Workflow](docs/setup-prompt.md)
