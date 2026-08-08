# Agents Instructions

## Safe Shell Policy

For this project, ALWAYS prefer the `safe-shell` wrapper for any shell command.

**Correct:**
```bash
python3 /home/guest/.config/opencode/skills/safe-shell/safe_shell.py <command>
```

**Only invoke the `bash` tool directly if `safe-shell` rejects or fails to handle the command.**

When `safe_shell.py` rejects a command, explain the restriction to the user and ask how they would like to proceed before falling back to direct `bash` invocation.
