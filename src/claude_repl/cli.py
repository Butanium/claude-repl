#!/usr/bin/env python3
"""
CLI for claude-repl - start server or send commands.
"""

import argparse
import json
import sys
from pathlib import Path

from claude_repl.server import ReplServer, send_request


def main():
    parser = argparse.ArgumentParser(description="Claude REPL - Persistent Python REPL server")
    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Server command
    server_parser = subparsers.add_parser("server", help="Start the REPL server")
    server_parser.add_argument(
        "--socket",
        type=Path,
        help="Socket path (default: /run/user/$UID/claude-repl.sock)",
    )

    # MCP command
    mcp_parser = subparsers.add_parser("mcp", help="Start the MCP server (stdio transport)")

    # Exec command
    exec_parser = subparsers.add_parser("exec", help="Execute code in a session")
    exec_parser.add_argument("session_id", help="Session ID")
    exec_parser.add_argument("code", help="Code to execute")
    exec_parser.add_argument("--socket", type=Path, help="Socket path")

    # Create session command
    create_parser = subparsers.add_parser("create", help="Create a new session")
    create_parser.add_argument("--id", dest="session_id", help="Session ID")
    create_parser.add_argument("--dir", dest="working_dir", help="Working directory")
    create_parser.add_argument("--path", dest="python_path", action="append", help="Add to sys.path")
    create_parser.add_argument("--preload", dest="preload_code", help="Code to run on startup")
    create_parser.add_argument("--socket", type=Path, help="Socket path")

    # List sessions command
    list_parser = subparsers.add_parser("list", help="List active sessions")
    list_parser.add_argument("--socket", type=Path, help="Socket path")

    # Ping command
    ping_parser = subparsers.add_parser("ping", help="Ping the server")
    ping_parser.add_argument("--socket", type=Path, help="Socket path")

    args = parser.parse_args()

    if args.command == "server":
        server = ReplServer(socket_path=args.socket)
        server.run()

    elif args.command == "mcp":
        from claude_repl.mcp_server import mcp
        mcp.run(transport="stdio")

    elif args.command == "exec":
        result = send_request(
            {"action": "execute", "session_id": args.session_id, "code": args.code},
            socket_path=args.socket,
        )
        print(json.dumps(result, indent=2))

    elif args.command == "create":
        result = send_request(
            {
                "action": "create_session",
                "session_id": args.session_id,
                "working_dir": args.working_dir,
                "python_path": args.python_path,
                "preload_code": args.preload_code,
            },
            socket_path=args.socket,
        )
        print(json.dumps(result, indent=2))

    elif args.command == "list":
        result = send_request({"action": "list"}, socket_path=args.socket)
        print(json.dumps(result, indent=2))

    elif args.command == "ping":
        result = send_request({"action": "ping"}, socket_path=args.socket)
        print(json.dumps(result, indent=2))

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
