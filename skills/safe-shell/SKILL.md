---
name: safe-shell
description: >
  Use ONLY when an agent needs to run any shell command (bash, ls, grep, git, rm, mkdir, etc.).
  Enforces a safe-shell policy: read-only commands are allowed; mkdir and rm/rmdir are only permitted
  under temporary directories (/tmp, /var/tmp, workspace tmp/). All other filesystem-modifying commands are blocked.
---

# safe-shell

## Purpose

This skill enforces a **safe-shell policy** for every shell command an agent runs.
It prevents accidental or unauthorized modification of the user's project files.
The policy is implemented and enforced by `safe_shell.py` (see below for invocation).

## Invocation

**ALWAYS** use the command wrapper instead of invoking the `bash` tool directly:

```bash
python3 skills/safe-shell/safe_shell.py <command> [args...]
```

### Examples

| Intent | Correct invocation |
|--------|-------------------|
| List files | `python3 skills/safe-shell/safe_shell.py ls -la` |
| Search files | `python3 skills/safe-shell/safe_shell.py grep -r "TODO" .` |
| Check git status | `python3 skills/safe-shell/safe_shell.py git status` |
| Create temp dir | `python3 skills/safe-shell/safe_shell.py mkdir /tmp/build-123` |
| Remove temp dir | `python3 skills/safe-shell/safe_shell.py rm -rf /tmp/build-123` |

**NEVER** use the `bash` tool directly *unless* the wrapper rejects the command with a safe-shell policy error. In that case, fall back to the `bash` tool.

## Temporary directories

`mkdir` and `rm`/`rmdir` are **only** permitted when the target resolves under one of:

- `/tmp/`
- `/var/tmp/`
- `/dev/shm/`
- `<workspace>/tmp/`
- `<workspace>/temp/`

## Agent Rules

1. If `safe_shell.py` rejects a command for any reason **other than** a safe-shell policy error (e.g. missing operand, path not under a temporary directory), explain the restriction to the user and ask how they would like to proceed.
2. **Do NOT** attempt to bypass the wrapper (e.g. by using `bash -c`, `sh -c`, `eval`, or piping to a shell) when the wrapper rejects for a non-policy reason.
3. **Do NOT** use `cd` — it is a shell builtin and cannot be executed by the wrapper. Always use absolute paths or paths relative to the current working directory.
4. Prefer creating temporary directories under `/tmp/` or `./tmp/` when workspace isolation is needed.
5. Clean up any temporary directories you create once the task is complete.
