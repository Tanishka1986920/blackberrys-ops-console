"""
Blackberrys Ops Console MCP Server
Supports both stdio (JSON-RPC 2.0) and HTTP JSON-RPC 2.0 transports with RBAC auth middleware.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_local_module(name: str, filename: str):
    path = Path(__file__).resolve().parent / filename
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


auth_mod = _load_local_module("mcp_auth_middleware", "auth_middleware.py")
tools_mod = _load_local_module("mcp_tools", "tools.py")

MCPAuthError = auth_mod.MCPAuthError
authenticate_mcp_actor = auth_mod.authenticate_mcp_actor
enforce_tool_rbac = auth_mod.enforce_tool_rbac
TOOL_DEFINITIONS = tools_mod.TOOL_DEFINITIONS
TOOLS_BY_NAME = tools_mod.TOOLS_BY_NAME
execute_mcp_tool = tools_mod.execute_mcp_tool


def _jsonrpc_ok(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id, code: int, message: str, data=None) -> dict:
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_jsonrpc_request(
    payload: dict,
    headers: Optional[dict] = None,
    backend_url: Optional[str] = None,
    local_client=None,
) -> Optional[dict]:
    """Process a single JSON-RPC 2.0 MCP message."""
    req_id = payload.get("id")
    method = payload.get("method", "")
    params = payload.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "ping":
        return _jsonrpc_ok(req_id, {"status": "ok"})

    if method == "initialize":
        return _jsonrpc_ok(
            req_id,
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {
                    "name": "blackberrys-ops-mcp",
                    "version": "1.0.0",
                },
            },
        )

    if method == "tools/list":
        public_tools = [
            {
                "name": t["name"],
                "description": f"{t['description']} [Requires: {t['required_permission']}]",
                "inputSchema": t["inputSchema"],
            }
            for t in TOOL_DEFINITIONS
        ]
        return _jsonrpc_ok(req_id, {"tools": public_tools})

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        if tool_name not in TOOLS_BY_NAME:
            return _jsonrpc_error(req_id, -32601, f"Unknown tool '{tool_name}'.")

        tool_meta = TOOLS_BY_NAME[tool_name]
        try:
            auth_ctx = authenticate_mcp_actor(
                headers=headers,
                backend_url=backend_url,
                local_client=local_client,
            )
            enforce_tool_rbac(auth_ctx["actor"], tool_meta["required_permission"])
        except MCPAuthError as exc:
            return _jsonrpc_error(req_id, exc.code, exc.message)

        status_code, result_data = execute_mcp_tool(
            tool_name=tool_name,
            arguments=arguments,
            auth_headers=auth_ctx["headers"],
            backend_url=backend_url,
            local_client=local_client,
        )

        is_error = status_code >= 400
        return _jsonrpc_ok(
            req_id,
            {
                "isError": is_error,
                "actor": auth_ctx["actor"],
                "status_code": status_code,
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(result_data, indent=2),
                    }
                ],
                "structuredContent": result_data,
            },
        )

    return _jsonrpc_error(req_id, -32601, f"Method '{method}' not supported.")


def run_stdio_server(backend_url: Optional[str] = None) -> None:
    """Run MCP server over stdin/stdout (newline-delimited JSON-RPC 2.0)."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(json.dumps(_jsonrpc_error(None, -32700, f"Parse error: {exc}")) + "\n")
            sys.stdout.flush()
            continue

        reply = handle_jsonrpc_request(msg, headers={}, backend_url=backend_url)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


def create_http_app(backend_url: Optional[str] = None):
    from flask import Flask, jsonify, request

    mcp_app = Flask("blackberrys_mcp_http")

    @mcp_app.after_request
    def add_cors(resp):
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Agent-API-Key, X-Agent-ID"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        return resp

    @mcp_app.route("/mcp", methods=["OPTIONS"])
    def mcp_preflight():
        return ("", 204)

    @mcp_app.get("/health")
    def mcp_health():
        return jsonify({"status": "ok", "server": "blackberrys-ops-mcp", "transport": "http-jsonrpc", "tools": len(TOOL_DEFINITIONS)})

    @mcp_app.get("/mcp/tools")
    def mcp_tools_rest():
        return jsonify({"tools": TOOL_DEFINITIONS})

    @mcp_app.post("/mcp")
    def mcp_rpc():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify(_jsonrpc_error(None, -32600, "Invalid JSON-RPC request object.")), 400
        headers = {k: v for k, v in request.headers.items()}
        reply = handle_jsonrpc_request(payload, headers=headers, backend_url=backend_url)
        if reply is None:
            return ("", 204)
        status = 200
        if "error" in reply:
            code = reply["error"].get("code")
            if code == -32001:
                status = 401
            elif code == -32003:
                status = 403
        return jsonify(reply), status

    return mcp_app


def main():
    parser = argparse.ArgumentParser(description="Blackberrys Ops Console MCP Server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="http")
    parser.add_argument("--host", default=os.getenv("MCP_SERVER_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MCP_SERVER_PORT", "8001")))
    parser.add_argument("--backend-url", default=os.getenv("BACKEND_BASE_URL", "http://127.0.0.1:5000"))
    args = parser.parse_args()

    if args.transport == "stdio":
        run_stdio_server(backend_url=args.backend_url)
    else:
        app = create_http_app(backend_url=args.backend_url)
        app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
