# Authentication & Role-Based Access Control (RBAC)

Blackberrys Ops Console enforces strict authentication and RBAC across **Human Admins**, **AI Agents**, and **MCP Tool Calls**.

## 1. Human Authentication & Roles

Human users sign in via `POST /api/auth/login` with email and password (bcrypt-hashed in `users` table) and receive a signed `HS256` JWT carrying their `role` and `permissions`.

| Role | Demo Email | Demo Password | Allowed Operations | Blocked Operations |
| :--- | :--- | :--- | :--- | :--- |
| `admin` | `admin@blackberrys.com` | `Admin@123` | Full CRUD, Excel upload/export, Prompt CRUD & Dashboards, Setup Workflow, User/Audit inspection | None |
| `inventory_manager` | `manager@blackberrys.com` | `Manager@123` | Read/Create/Update SKUs, Excel upload/export, Prompt CRUD & Dashboards | Delete SKU (`403`), Setup/User Admin (`403`) |
| `analyst` | `analyst@blackberrys.com` | `Analyst@123` | Read inventory/sales, Export CSV/XLSX, Read-only Prompts, Generate Dashboards | Create/Update/Delete SKUs (`403`), Excel Upload (`403`), Write Prompts (`403`) |

## 2. AI Agent Login & Token Flow

AI agents authenticate separately from human users:
1. **Discovery**: An agent fetches `GET /.well-known/agent-catalog.json` to discover endpoints and auth methods.
2. **Agent Login**: The agent sends `POST /api/agent/auth/login` with `{ "agent_id": "...", "api_key": "..." }`.
3. **Token Issuance**: The backend verifies the bcrypt-hashed API key in `agent_clients`, records `last_used_at`, and issues a scoped 8-hour Agent JWT (`actor_type: "agent"`).
4. **Authenticated Requests**: The agent calls `/api/agent/v1/*` with `Authorization: Bearer <agent_jwt>` (or `X-Agent-API-Key` header).

| Agent ID | API Key | Role | Capabilities |
| :--- | :--- | :--- | :--- |
| `agent-ops-admin` | `bb_agent_admin_key_2026` | `agent_admin` | Full CRUD + Sales + Prompt + MCP execution |
| `agent-restock-bot` | `bb_agent_operator_key_2026` | `agent_operator` | Read, Create, Restock/Update, Record Sale (Delete blocked with `403`) |
| `agent-bi-reader` | `bb_agent_reader_key_2026` | `agent_reader` | Read-only catalog, sales, exports, read-only prompts (all mutations blocked with `403`) |

## 3. MCP Server Authentication Middleware

Every `tools/call` request hitting `mcp-server/server.py` (over `stdio` or HTTP `/mcp`) passes through `mcp-server/auth_middleware.py`:
- Missing or invalid credentials return JSON-RPC error `-32001` (HTTP `401`).
- Valid credentials whose role lacks the tool's `required_permission` (e.g., `agent_reader` calling `update_stock` or `agent_operator` calling `delete_product`) return JSON-RPC error `-32003` (HTTP `403`) and write a `DENIED` entry to `audit_logs`.
