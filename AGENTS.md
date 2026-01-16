# Claude REPL - Agent Instructions

This tool provides a persistent Python REPL server that avoids package reload overhead. Use it when you need to run multiple Python commands that share state or require heavy imports.

## When to Use

- **Heavy imports**: torch, transformers, nnterp, etc. take 20-30 seconds to load. Use REPL to load once.
- **Iterative work**: Testing code incrementally where variables should persist between calls.
- **Complex workflows**: Multi-step operations that share state (e.g., load model → compile config → query).

## Quick Start

### 1. Start the server (run once)

The server must be started with the Python environment that has your packages:

```bash
/path/to/project/.venv/bin/python -c "
import sys
sys.path.insert(0, '/path/to/claude-repl/src')
from claude_repl.server import ReplServer
ReplServer().run()
"
```

### 2. Create a session with preloaded imports

```bash
cat > /run/user/$(id -u)/create_session.json << 'EOF'
{
  "action": "create_session",
  "session_id": "main",
  "python_path": ["/path/to/project/src"],
  "preload_code": "import torch\nfrom mylib import Model\nprint('Ready!')"
}
EOF
cat /run/user/$(id -u)/create_session.json | nc -U /run/user/$(id -u)/claude-repl.sock
```

### 3. Execute code

```bash
echo '{"action":"execute","session_id":"main","code":"print(torch.cuda.is_available())"}' | nc -U /run/user/$(id -u)/claude-repl.sock
```

## JSON Protocol

All communication uses JSON over Unix socket at `/run/user/$UID/claude-repl.sock`.

### Actions

| Action | Parameters | Description |
|--------|------------|-------------|
| `ping` | - | Health check, returns `{"status": "pong"}` |
| `create_session` | `session_id`, `python_path`, `preload_code` | Create new session |
| `execute` | `session_id`, `code` | Execute code in session |
| `export_notebook` | `session_id`, `path` | Export session history as Jupyter notebook |
| `shutdown` | `session_id` | Shutdown a session |
| `list` | - | List all sessions |

### Response Format

```json
{
  "session_id": "main",
  "execution_count": 5,
  "output": "stdout here",
  "stderr": "stderr here",
  "result": "repr of expression result or null",
  "error": "traceback if exception or null"
}
```

## Tips for Agents

1. **Use JSON files for complex code**: Shell escaping is tricky. Write code to a file, then:
   ```bash
   python3 -c "
   import json
   code = open('/run/user/$(id -u)/code.py').read()
   print(json.dumps({'action': 'execute', 'session_id': 'main', 'code': code}))
   " | nc -U /run/user/$(id -u)/claude-repl.sock
   ```

2. **Check if server is running**: `echo '{"action":"ping"}' | timeout 5 nc -U /run/user/$(id -u)/claude-repl.sock`

3. **Variables persist**: After `x = 42` in one call, `print(x)` works in the next.

4. **Single-threaded**: The server handles one request at a time. Long-running code blocks other requests.

5. **Start server from correct venv**: The server inherits the Python environment it was started with. Start it from the project's venv to access project packages.

6. **Export to notebook**: Convert your session to a Jupyter notebook for sharing/reproducibility:
   ```bash
   echo '{"action":"export_notebook","session_id":"main","path":"./experiment.ipynb"}' | nc -U /run/user/$(id -u)/claude-repl.sock
   ```

## Claude Code Skill

A Claude Code skill is available in `skill/SKILL.md`. To install:

```bash
# Install the skill
mkdir -p ~/.claude/skills/repl
cp skill/SKILL.md ~/.claude/skills/repl/SKILL.md

# Install git hooks to auto-sync skill on commit
./hooks/install.sh
```

The pre-commit hook automatically syncs any changes to `skill/SKILL.md` to your local Claude skills directory.
