---
name: rlm
description: Process large codebases (>100 files) using the Recursive Language Model pattern. Treats code as an external environment, using parallel background agents to map-reduce complex tasks without context rot.
triggers:
  - "analyze codebase"
  - "scan all files"
  - "large repository"
  - "RLM"
  - "find usage of X across the project"
---

# Recursive Language Model (RLM) Skill (Opencode Adapted)

## Core Philosophy
**"Context is an external resource, not a local variable."**

When this skill is active, you are the **Root Node** of a Recursive Language Model system. Your job is NOT to read code, but to write programs (plans) that orchestrate sub-agents to read code.

## Protocol: The RLM Loop

### Phase 1: Choose Your Engine
Decide based on the nature of the data:

| Engine | Use Case | Tool |
|--------|----------|------|
| **Native Mode** | General codebase traversal, structure, quick scans. | `Glob` and `Grep` tools + `Task(subagent_type="explore")` |
| **Strict Mode** | Dense data (huge logs/CSV/single files), streaming. | `python3 skills/rlm/rlm.py` |

### Phase 2: Index & Filter (The "Peeking" Phase)
**Goal**: Identify relevant data without loading it.
1.  **Native**: Use `Glob` to list candidate files and `Grep` to confirm.
2.  **Strict**: Use `python3 skills/rlm/rlm.py peek` (regex/ignore-case, bounded results).
    - Example:
      - `python3 skills/rlm/rlm.py peek --path . --include "**/*.py" --regex --ignore-case --context 160 --max-results 100 "def\\s+handler"`
    - *RLM Pattern*: Build a precise target list using cheap filters, then distribute.

### Phase 3: Parallel Map (The "Sub-Query" Phase)
**Goal**: Process chunks in parallel using fresh contexts.
1.  **Divide**: Split the work into atomic units.
    - **Strict Mode**: Stream chunk to JSONL (preferred) to avoid huge arrays:
      - `python3 skills/rlm/rlm.py chunk --path logs --pattern "**/*.log" --chunk-size 8192 --overlap 512 --jsonl > chunks.jsonl`
    - Supports bytes or line-based chunking via `--by-lines N`.
2.  **Spawn**: Use the `Task` tool (subagent_type="explore") to launch parallel agents.
    - Launch 3–5+ agents in parallel for broad tasks.
    - Give each background agent exactly one chunk or file path.
    - Ask for JSON-only output: "Return ONLY a JSON object list of findings."

### Phase 4: Reduce & Synthesize (The "Aggregation" Phase)
**Goal**: Combine results into a coherent answer.
1.  **Collect**: Read sub-agent outputs or load JSONL lines.
2.  **Synthesize**: Look for patterns, consensus, or specific answers; include source refs.
3.  **Refine**: If incomplete, recurse RLM on the missing pieces only.

## Safety & Performance Protocols (Mitigation Strategies)

### 1. Context Overload Prevention (The "Reduce" Bottleneck)
- **JSON Protocol**: Force sub-agents to return structured JSON only.
  - Prompt: "Return ONLY a JSON object list of findings. No markdown."
- **JSONL Buffer**: For large outputs, use JSONL files instead of chat.
  - Path: `tmp/rlm_run_<timestamp>/agent_<id>.jsonl`; return only the filename.
  - Hygiene: ignore `tmp/` in VCS; delete when done.

### 2. Tool Adaptation
- Prefer `Glob`/`Grep` tools for broad scans; `Task(subagent_type="explore")` for parallel reads.
- Use the workspace-relative path for `rlm.py`: `skills/rlm/rlm.py`.

## Critical Instructions

1.  **NEVER** load more than 3–5 files into main context simultaneously.
2.  **ALWAYS** prefer `Task` agents for reading/analyzing when file count > 1.
3.  **Use `rlm.py`** for streaming chunking of large files; prefer `--jsonl`.
4.  **Python is your Memory**: For state across many files, write a Python summarizer (or use `rlm.py`).
5.  Default excludes applied: `.git`, `node_modules`, `.venv`, `__pycache__`, `dist`, `build`, `target`, `.next`, `.cache`.
