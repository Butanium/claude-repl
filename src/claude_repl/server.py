"""
REPL Server - Unix socket server that executes Python code in a persistent interpreter.
"""

import os
import socket
import sys
import traceback
import json
import uuid
from io import StringIO
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field


@dataclass
class ExecutionRecord:
    """Record of a single code execution."""

    code: str
    stdout: str
    stderr: str
    result: Optional[str]
    error: Optional[str]
    execution_count: int


@dataclass
class ReplSession:
    """A REPL session with its own namespace."""

    session_id: str
    namespace: dict = field(default_factory=dict)
    execution_count: int = 0
    history: list[ExecutionRecord] = field(default_factory=list)

    def __post_init__(self):
        # Initialize with builtins
        self.namespace["__builtins__"] = __builtins__


class ReplServer:
    """
    Unix socket server that maintains persistent Python sessions.

    Each session has its own namespace, so variables persist between executions.
    """

    def __init__(self, socket_path: Optional[Path] = None):
        self.socket_path = socket_path or Path(f"/run/user/{os.getuid()}/claude-repl.sock")
        self.sessions: dict[str, ReplSession] = {}
        self.server: Optional[socket.socket] = None

    def create_session(
        self,
        session_id: Optional[str] = None,
        working_dir: Optional[str] = None,
        python_path: Optional[list[str]] = None,
        preload_code: Optional[str] = None,
    ) -> dict:
        """
        Create a new REPL session.

        Args:
            session_id: Optional custom session ID (auto-generated if not provided)
            working_dir: Working directory to use for the session
            python_path: Additional paths to add to sys.path
            preload_code: Code to execute on session startup (e.g., imports)

        Returns:
            Session info dict
        """
        session_id = session_id or str(uuid.uuid4())

        if session_id in self.sessions:
            return {"error": f"Session {session_id} already exists"}

        session = ReplSession(session_id=session_id)

        # Add paths
        if python_path:
            for p in python_path:
                if p not in sys.path:
                    sys.path.insert(0, p)

        # Change working directory if specified
        if working_dir:
            os.chdir(working_dir)
            session.namespace["__working_dir__"] = working_dir

        # Execute preload code
        preload_output = ""
        preload_error = None
        if preload_code:
            result = self._execute_in_session(session, preload_code)
            preload_output = result.get("output", "")
            if result.get("error"):
                preload_error = result["error"]

        self.sessions[session_id] = session

        return {
            "session_id": session_id,
            "status": "created",
            "preload_output": preload_output,
            "preload_error": preload_error,
        }

    def _execute_in_session(self, session: ReplSession, code: str, record_history: bool = True) -> dict:
        """Execute code in a session and return results."""
        session.execution_count += 1

        # Capture stdout/stderr
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout = stdout_capture = StringIO()
        sys.stderr = stderr_capture = StringIO()

        result = None
        error = None

        try:
            # Try eval first (for expressions that return a value)
            try:
                result = eval(code, session.namespace)
            except SyntaxError:
                # Fall back to exec (for statements)
                exec(code, session.namespace)
                result = None
        except Exception:
            error = traceback.format_exc()
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr

        stdout_output = stdout_capture.getvalue()
        stderr_output = stderr_capture.getvalue()
        result_repr = repr(result) if result is not None else None

        if record_history:
            session.history.append(ExecutionRecord(
                code=code,
                stdout=stdout_output,
                stderr=stderr_output,
                result=result_repr,
                error=error,
                execution_count=session.execution_count,
            ))

        return {
            "session_id": session.session_id,
            "execution_count": session.execution_count,
            "output": stdout_output,
            "stderr": stderr_output,
            "result": result_repr,
            "error": error,
        }

    def execute_code(self, session_id: str, code: str) -> dict:
        """Execute code in an existing session."""
        if session_id not in self.sessions:
            return {"error": f"Session {session_id} not found"}

        session = self.sessions[session_id]
        return self._execute_in_session(session, code)

    def shutdown_session(self, session_id: str) -> dict:
        """Shutdown a session and clean up its namespace."""
        if session_id not in self.sessions:
            return {"error": f"Session {session_id} not found"}

        del self.sessions[session_id]
        return {"status": "shutdown", "session_id": session_id}

    def list_sessions(self) -> dict:
        """List all active sessions."""
        return {
            "sessions": [
                {
                    "session_id": s.session_id,
                    "execution_count": s.execution_count,
                    "variables": list(s.namespace.keys())[:20],  # First 20 vars
                }
                for s in self.sessions.values()
            ]
        }

    def export_notebook(self, session_id: str, path: str) -> dict:
        """
        Export session history as a Jupyter notebook.

        Args:
            session_id: The session to export
            path: Output path for the .ipynb file

        Returns:
            Dict with status and path, or error
        """
        if session_id not in self.sessions:
            return {"error": f"Session {session_id} not found"}

        session = self.sessions[session_id]

        if not session.history:
            return {"error": "Session has no execution history to export"}

        cells = []
        for record in session.history:
            outputs = []

            # Add stdout if present
            if record.stdout:
                outputs.append({
                    "output_type": "stream",
                    "name": "stdout",
                    "text": record.stdout.splitlines(keepends=True),
                })

            # Add stderr if present
            if record.stderr:
                outputs.append({
                    "output_type": "stream",
                    "name": "stderr",
                    "text": record.stderr.splitlines(keepends=True),
                })

            # Add result if present (as execute_result)
            if record.result is not None:
                outputs.append({
                    "output_type": "execute_result",
                    "execution_count": record.execution_count,
                    "data": {"text/plain": record.result},
                    "metadata": {},
                })

            # Add error if present
            if record.error:
                outputs.append({
                    "output_type": "error",
                    "ename": "Error",
                    "evalue": "",
                    "traceback": record.error.splitlines(),
                })

            cells.append({
                "cell_type": "code",
                "execution_count": record.execution_count,
                "metadata": {},
                "source": record.code.splitlines(keepends=True),
                "outputs": outputs,
            })

        notebook = {
            "nbformat": 4,
            "nbformat_minor": 5,
            "metadata": {
                "kernelspec": {
                    "display_name": "Python 3",
                    "language": "python",
                    "name": "python3",
                },
                "language_info": {
                    "name": "python",
                    "version": sys.version.split()[0],
                },
            },
            "cells": cells,
        }

        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(notebook, indent=2))

        return {
            "status": "exported",
            "path": str(output_path),
            "cell_count": len(cells),
            "session_id": session_id,
        }

    def handle_request(self, request: dict) -> dict:
        """Handle a JSON request and return a JSON response."""
        action = request.get("action")

        if action == "create_session":
            return self.create_session(
                session_id=request.get("session_id"),
                working_dir=request.get("working_dir"),
                python_path=request.get("python_path"),
                preload_code=request.get("preload_code"),
            )
        elif action == "execute":
            return self.execute_code(
                session_id=request.get("session_id"),
                code=request.get("code", ""),
            )
        elif action == "shutdown":
            return self.shutdown_session(session_id=request.get("session_id"))
        elif action == "list":
            return self.list_sessions()
        elif action == "export_notebook":
            return self.export_notebook(
                session_id=request.get("session_id"),
                path=request.get("path", ""),
            )
        elif action == "ping":
            return {"status": "pong"}
        else:
            return {"error": f"Unknown action: {action}"}

    def handle_client(self, conn: socket.socket):
        """Handle a single client connection."""
        try:
            data = conn.recv(1024 * 1024).decode()  # 1MB max
            if not data:
                return

            try:
                request = json.loads(data)
            except json.JSONDecodeError as e:
                response = {"error": f"Invalid JSON: {e}"}
            else:
                response = self.handle_request(request)

            conn.sendall(json.dumps(response).encode())
        except Exception as e:
            try:
                conn.sendall(json.dumps({"error": str(e)}).encode())
            except Exception:
                pass
        finally:
            conn.close()

    def run(self):
        """Run the server (blocking)."""
        # Clean up old socket
        if self.socket_path.exists():
            self.socket_path.unlink()

        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(self.socket_path))
        self.server.listen(5)

        print(f"Claude REPL server listening on {self.socket_path}", flush=True)

        try:
            while True:
                conn, _ = self.server.accept()
                self.handle_client(conn)
        except KeyboardInterrupt:
            print("\nShutting down...", flush=True)
        finally:
            self.server.close()
            self.socket_path.unlink(missing_ok=True)


def send_request(request: dict, socket_path: Optional[Path] = None) -> dict:
    """Send a request to a running REPL server and return the response."""
    socket_path = socket_path or Path(f"/run/user/{os.getuid()}/claude-repl.sock")

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(str(socket_path))
        sock.sendall(json.dumps(request).encode())

        # Read response
        chunks = []
        while True:
            chunk = sock.recv(1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
            # Try to parse - if valid JSON, we're done
            try:
                json.loads(b"".join(chunks).decode())
                break
            except json.JSONDecodeError:
                continue

        return json.loads(b"".join(chunks).decode())
    finally:
        sock.close()
