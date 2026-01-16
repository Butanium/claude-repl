"""
Claude REPL MCP Server - Model Context Protocol interface for the REPL server.

This MCP server can either:
1. Connect to an existing REPL server via Unix socket (if CLAUDE_REPL_SOCKET is set)
2. Run the REPL server in-process (default)
"""

import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional, Dict, Any

from fastmcp import FastMCP

from claude_repl.server import ReplServer, send_request

# Initialize MCP server
mcp = FastMCP("claude-repl")

# Global server instance (for in-process mode)
_server: Optional[ReplServer] = None
_external_socket: Optional[Path] = None


def get_socket_path() -> Path:
    """Get the socket path from env or default."""
    if "CLAUDE_REPL_SOCKET" in os.environ:
        return Path(os.environ["CLAUDE_REPL_SOCKET"])
    return Path(f"/run/user/{os.getuid()}/claude-repl.sock")


def ensure_server() -> ReplServer:
    """Ensure the in-process server is running."""
    global _server
    if _server is None:
        _server = ReplServer()
    return _server


def is_external_server() -> bool:
    """Check if we're using an external server."""
    return "CLAUDE_REPL_SOCKET" in os.environ and get_socket_path().exists()


def call_server(request: dict) -> dict:
    """Send request to server (external or in-process)."""
    if is_external_server():
        return send_request(request, get_socket_path())
    else:
        return ensure_server().handle_request(request)


@mcp.tool
async def start_session(
    session_id: Optional[str] = None,
    working_dir: Optional[str] = None,
    python_path: Optional[list[str]] = None,
    preload_code: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Start a new REPL session with optional preloaded packages.

    This creates a persistent Python interpreter session where variables
    and imports persist between execute_code calls. Use preload_code to
    load heavy packages (torch, transformers, etc.) once.

    Args:
        session_id: Optional custom session ID (auto-generated if not provided)
        working_dir: Working directory for the session
        python_path: Additional paths to add to sys.path (e.g., ["./src"])
        preload_code: Python code to run on startup (e.g., imports)

    Returns:
        Dictionary with:
        - session_id: The session identifier
        - status: "created"
        - preload_output: Output from preload_code (if any)
        - preload_error: Error from preload_code (if any)

    Example:
        start_session(
            working_dir="/path/to/project",
            python_path=["./src"],
            preload_code="import torch; from mylib import Model"
        )
    """
    return call_server({
        "action": "create_session",
        "session_id": session_id,
        "working_dir": working_dir,
        "python_path": python_path,
        "preload_code": preload_code,
    })


@mcp.tool
async def execute_code(session_id: str, code: str) -> Dict[str, Any]:
    """
    Execute Python code in an existing REPL session.

    Variables defined in previous calls persist. Stdout/stderr are captured
    and returned. If the code is an expression, its result is also returned.

    Args:
        session_id: The session ID from start_session
        code: Python code to execute

    Returns:
        Dictionary with:
        - session_id: The session ID
        - execution_count: Number of executions in this session
        - output: Captured stdout
        - stderr: Captured stderr
        - result: String repr of expression result (if code was an expression)
        - error: Traceback string (if an exception occurred)
    """
    return call_server({
        "action": "execute",
        "session_id": session_id,
        "code": code,
    })


@mcp.tool
async def shutdown_session(session_id: str) -> Dict[str, Any]:
    """
    Shutdown a REPL session and clean up its namespace.

    Args:
        session_id: The session ID to shutdown

    Returns:
        Dictionary with:
        - status: "shutdown"
        - session_id: The session ID
    """
    return call_server({
        "action": "shutdown",
        "session_id": session_id,
    })


@mcp.tool
async def list_sessions() -> Dict[str, Any]:
    """
    List all active REPL sessions.

    Returns:
        Dictionary with:
        - sessions: List of session info dicts
    """
    return call_server({"action": "list"})


@mcp.tool
async def ping() -> Dict[str, Any]:
    """
    Check if the REPL server is responsive.

    Returns:
        Dictionary with status: "pong"
    """
    return call_server({"action": "ping"})


# Main entry point for STDIO transport
if __name__ == "__main__":
    mcp.run(transport="stdio")
