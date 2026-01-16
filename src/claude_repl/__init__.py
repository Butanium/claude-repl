"""
Claude REPL - Persistent Python REPL server for Claude Code.

Avoids the overhead of reloading heavy packages (torch, transformers, etc.)
on every code execution by keeping a Python interpreter running.
"""

__version__ = "0.1.0"
