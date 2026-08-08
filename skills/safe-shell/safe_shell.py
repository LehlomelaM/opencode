#!/usr/bin/env python3
"""
safe_shell.py - Restricted shell command wrapper for opencode safe-shell skill.

Usage:
    python3 skills/safe-shell/safe_shell.py <command> [args...]

Policy:
    - READ-ONLY commands are allowed (ls, grep, cat, git status, etc.).
    - git subcommands are restricted to read-only operations.
    - mkdir is allowed ONLY for paths under allowed temporary directories.
    - rm / rmdir are allowed ONLY for paths under allowed temporary directories.
    - All other commands that modify the filesystem are BLOCKED.
"""

import os
import sys
import subprocess

# ---------------------------------------------------------------------------
# Allowlists
# ---------------------------------------------------------------------------

ALLOWED_READ_ONLY_COMMANDS = {
    "ls", "cat", "head", "tail", "less", "more",
    "grep", "rg", "find", "awk", "sort", "uniq", "wc", "cut", "tr",
    "which", "whereis", "file", "stat", "lsof",
    "ps", "top", "htop", "uptime", "free", "df", "du", "vmstat", "iostat",
    "uname", "hostname", "whoami", "id", "groups", "date", "cal", "time",
    "env", "printenv", "echo", "pwd", "true", "false", "yes", "seq",
    "git",
}

ALLOWED_GIT_SUBCOMMANDS = {
    "status", "log", "diff", "blame", "show", "branch", "remote", "config", "tag", "stash",
}

# For some git subcommands, only specific flags are read-only safe.
# e.g. `git stash list` is safe, but `git stash drop` is not.
GIT_FLAG_RESTRICTIONS = {
    "stash": {"list"},
    "remote": {"-v", "--verbose"},
    "config": {"--list", "-l"},
    "tag": {"-l", "--list"},
}

# ---------------------------------------------------------------------------
# Temp directory policy
# ---------------------------------------------------------------------------

CORE_TEMP_PREFIXES = ["/tmp/", "/var/tmp/", "/dev/shm/"]


def _get_allowed_temp_prefixes():
    """Return all allowed temporary directory prefixes (with trailing slash)."""
    prefixes = list(CORE_TEMP_PREFIXES)
    cwd = os.getcwd()
    for subdir in ("tmp", "temp"):
        p = os.path.join(cwd, subdir)
        prefixes.append(p + os.sep)
    return prefixes


def _is_under_temp(path):
    """Check whether *path* resolves to a location inside an allowed temp dir."""
    real = os.path.realpath(path)
    # Directories should be compared with a trailing slash to avoid partial
    # matches (e.g. /tmpfoo/ should not match /tmp/).
    if not real.endswith(os.sep):
        real += os.sep
    for prefix in _get_allowed_temp_prefixes():
        if real.startswith(prefix) or real == prefix.rstrip(os.sep):
            return True
    return False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _partition_args(args):
    """Split argv-like list into (flags, positional)."""
    flags = []
    positional = []
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("-"):
            flags.append(a)
            # Some flags consume a following value; handle the common ones
            # here so the value is not treated as a positional target path.
            if i + 1 < len(args) and not args[i + 1].startswith("-"):
                if a in ("-p", "--parents", "-m", "--mode", "-C", "--context"):
                    flags.append(args[i + 1])
                    i += 1
            i += 1
        else:
            positional.append(a)
            i += 1
    return flags, positional


# ---------------------------------------------------------------------------
# Validators
# ---------------------------------------------------------------------------

def _validate_git(args):
    if not args:
        return True  # bare `git` is harmless

    sub = args[0]
    if sub not in ALLOWED_GIT_SUBCOMMANDS:
        print(
            f"ERROR: git subcommand '{sub}' is not allowed by safe-shell policy.",
            file=sys.stderr,
        )
        return False

    if sub in GIT_FLAG_RESTRICTIONS:
        allowed = GIT_FLAG_RESTRICTIONS[sub]
        for token in args[1:]:
            if token.startswith("-") and token not in allowed:
                print(
                    f"ERROR: git {sub} flag '{token}' is not allowed by safe-shell policy.",
                    file=sys.stderr,
                )
                return False
    return True


def _validate_mkdir(args):
    flags, positional = _partition_args(args)
    if not positional:
        print("ERROR: mkdir: missing operand", file=sys.stderr)
        return False

    for target in positional:
        # The parent directory must already be (or resolve to) an allowed temp
        # directory because the dir itself does not yet exist.
        real = os.path.realpath(target)
        parent = os.path.dirname(real)
        if not parent or not _is_under_temp(parent):
            print(
                f"ERROR: mkdir: '{target}' is not under an allowed temporary directory.",
                file=sys.stderr,
            )
            return False
    return True


def _validate_rm(args):
    flags, positional = _partition_args(args)
    if not positional:
        print("ERROR: rm: missing operand", file=sys.stderr)
        return False

    for target in positional:
        real = os.path.realpath(target)
        if not _is_under_temp(real):
            print(
                f"ERROR: rm: '{target}' is not under an allowed temporary directory.",
                file=sys.stderr,
            )
            return False
    return True


def validate(parts):
    if not parts:
        print("ERROR: No command provided.", file=sys.stderr)
        return False

    cmd = parts[0]
    args = parts[1:]

    if cmd in ALLOWED_READ_ONLY_COMMANDS:
        if cmd == "git":
            return _validate_git(args)
        return True

    if cmd == "mkdir":
        return _validate_mkdir(args)

    if cmd in ("rm", "rmdir"):
        return _validate_rm(args)

    print(
        f"ERROR: Command '{cmd}' is not allowed by safe-shell policy.",
        file=sys.stderr,
    )
    return False


# ---------------------------------------------------------------------------
# Main entrypoint
# ---------------------------------------------------------------------------

def main():
    command_parts = sys.argv[1:]

    if not validate(command_parts):
        sys.exit(1)

    try:
        result = subprocess.run(command_parts, check=False)
        sys.exit(result.returncode)
    except FileNotFoundError:
        print(f"ERROR: command not found: {command_parts[0]}", file=sys.stderr)
        sys.exit(127)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
