# System Architecture — Blackberrys Ops Console

The platform connects a human-facing Admin Ops Console, a Prompt-to-DB NLP engine, an authenticated Agentic JSON layer, and a dual-transport MCP Server over a single RBAC-enforced Flask & SQLAlchemy backend.

```mermaid
flowchart TB
    subgraph Clients["Human & AI Consumers"]
        UI["Blackberrys Ops Console UI\n(Inventory, Dashboards, Agentic & MCP Tabs)"]
        EXT_AGENT["External AI Agent / HTTP Client"]
        MCP_CLIENT["MCP Host (Claude / Cursor / Antigravity)"]
    end

    subgraph Auth["Authentication & RBAC Layer"]
        JWT_AUTH["Human JWT Auth\n(admin, inventory_manager, analyst)"]
        AGENT_AUTH["Agent Auth & API Key Middleware\n(agent_admin, agent_operator, agent_reader)"]
    end

    subgraph Core["Backend Core (Flask + Python 3.12)"]
        INV_API["Inventory & Excel API\n(/api/inventory, /upload, /export)"]
        PROMPT_ENG["Prompt-to-DB Engine\n(CRUD, Exports, Dynamic Dashboards)"]
        AGENT_JSON["Agentic JSON Layer\n(/.well-known/agent-catalog.json, /api/agent/v1/*)"]
        SETUP_WF["Phase 4 Setup Workflow\n(/api/setup/generate & setup_brand_site.py)"]
    end

    subgraph MCP["MCP Server (mcp-server/server.py)"]
        MCP_SRV["JSON-RPC 2.0 Server\n(stdio & HTTP :8001/mcp)"]
        MCP_MW["MCP Auth & Tool RBAC Middleware"]
    end

    DB[("SQLite / PostgreSQL\nProducts, Sales, Users, Agents, AuditLogs")]

    UI -->|Bearer JWT| JWT_AUTH
    EXT_AGENT -->|API Key / Agent JWT| AGENT_AUTH
    MCP_CLIENT -->|JSON-RPC 2.0| MCP_SRV
    MCP_SRV --> MCP_MW
    MCP_MW -->|Verified Agent Credentials| AGENT_AUTH

    JWT_AUTH --> INV_API
    JWT_AUTH --> PROMPT_ENG
    JWT_AUTH --> SETUP_WF
    AGENT_AUTH --> AGENT_JSON
    AGENT_AUTH --> INV_API
    AGENT_AUTH --> PROMPT_ENG

    INV_API --> DB
    PROMPT_ENG --> DB
    AGENT_JSON --> DB
    SETUP_WF --> DB
```
