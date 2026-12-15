-- ============================================================================
-- Blackberrys Ops Console - Relational Database Schema (SQLite / PostgreSQL)
-- ============================================================================

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email VARCHAR(120) UNIQUE NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(40) NOT NULL CHECK (role IN ('admin', 'inventory_manager', 'analyst')),
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS agent_clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id VARCHAR(80) UNIQUE NOT NULL,
    name VARCHAR(120) NOT NULL,
    api_key_hash VARCHAR(255) NOT NULL,
    api_key_prefix VARCHAR(24) NOT NULL,
    role VARCHAR(40) NOT NULL CHECK (role IN ('agent_admin', 'agent_operator', 'agent_reader')),
    description TEXT DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    last_used_at TIMESTAMP NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku VARCHAR(40) UNIQUE NOT NULL,
    name VARCHAR(200) NOT NULL,
    category VARCHAR(80) NOT NULL,
    warehouse VARCHAR(100) NOT NULL,
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0),
    reorder_threshold INTEGER NOT NULL DEFAULT 15 CHECK (reorder_threshold >= 0),
    brand VARCHAR(80) NOT NULL DEFAULT 'Blackberrys',
    shopify_product_id VARCHAR(64) NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sales_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_ref VARCHAR(60) UNIQUE NOT NULL,
    sku VARCHAR(40) NOT NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price INTEGER NOT NULL CHECK (unit_price >= 0),
    total_amount INTEGER NOT NULL CHECK (total_amount >= 0),
    channel VARCHAR(60) NOT NULL DEFAULT 'D2C Web',
    warehouse VARCHAR(100) NOT NULL,
    quarter VARCHAR(16) NOT NULL DEFAULT 'Q4',
    sold_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sku) REFERENCES products (sku) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS prompt_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_type VARCHAR(20) NOT NULL,
    actor_id VARCHAR(120) NOT NULL,
    role VARCHAR(40) NOT NULL,
    prompt_text TEXT NOT NULL,
    intent VARCHAR(60) NOT NULL,
    status VARCHAR(30) NOT NULL,
    response_summary TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_type VARCHAR(20) NOT NULL,
    actor_id VARCHAR(120) NOT NULL,
    role VARCHAR(40) NOT NULL,
    action VARCHAR(80) NOT NULL,
    target VARCHAR(120) NOT NULL,
    status VARCHAR(30) NOT NULL,
    details TEXT DEFAULT '',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
