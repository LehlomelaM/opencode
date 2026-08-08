import os
import sys
import glob
import json
import math
import fnmatch
import re
from pathlib import Path
from typing import List, Dict, Any, Iterable, Optional, Tuple


DEFAULT_EXCLUDES = [
    "**/.git/**",
    "**/node_modules/**",
    "**/.venv/**",
    "**/venv/**",
    "**/__pycache__/**",
    "**/dist/**",
    "**/build/**",
    "**/target/**",
    "**/.next/**",
    "**/.cache/**",
]


def path_matches(path: str, patterns: List[str]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatch(path, pat):
            return True
    return False


def should_exclude(path: str, excludes: List[str]) -> bool:
    return path_matches(path, excludes)


def is_binary_file(path: Path, sample: int = 4096) -> bool:
    try:
        with path.open("rb") as f:
            chunk = f.read(sample)
        return b"\0" in chunk
    except Exception:
        return True


def iter_target_files(
    root: Path,
    includes: List[str],
    excludes: List[str],
    max_bytes_per_file: int,
    include_binary: bool,
) -> Iterable[Path]:
    all_files = glob.glob(str(root / "**/*"), recursive=True)
    for f in all_files:
        p = Path(f)
        if not p.is_file():
            continue
        sp = str(p)
        if excludes and should_exclude(sp, excludes):
            continue
        if includes and not path_matches(sp, includes):
            continue
        try:
            size = p.stat().st_size
        except Exception:
            continue
        if size > max_bytes_per_file:
            continue
        if not include_binary and is_binary_file(p):
            continue
        yield p


class RLMContext:
    def __init__(self, root_dir: str = "."):
        self.root = Path(root_dir)
        self.index: Dict[str, str] = {}
        self.chunk_size = 5000

    def load_context(self, pattern: str = "**/*", recursive: bool = True):
        files = glob.glob(str(self.root / pattern), recursive=recursive)
        loaded_count = 0
        total = 0
        for f in files:
            path = Path(f)
            if path.is_file() and not any(p in str(path) for p in ['.git', '__pycache__', 'node_modules']):
                try:
                    content = path.read_text(errors='ignore')
                    self.index[str(path)] = content
                    loaded_count += 1
                    total += len(content)
                except Exception:
                    pass
        return f"RLM: Loaded {loaded_count} files into hidden context. Total size: {total} chars."

    def peek(self, query: str, context_window: int = 200) -> List[str]:
        results = []
        for path, content in self.index.items():
            if query in content:
                start = 0
                while True:
                    idx = content.find(query, start)
                    if idx == -1:
                        break
                    snippet_start = max(0, idx - context_window)
                    snippet_end = min(len(content), idx + len(query) + context_window)
                    snippet = content[snippet_start:snippet_end]
                    results.append(f"[{path}]: ...{snippet}...")
                    start = idx + 1
        return results[:20]

    def get_chunks(self, file_pattern: str = None) -> List[Dict[str, Any]]:
        chunks = []
        pattern = file_pattern or "*"
        targets = [f for f in self.index.keys() if fnmatch.fnmatch(f, pattern)]
        for path in targets:
            content = self.index[path]
            total_chunks = math.ceil(len(content) / self.chunk_size)
            for i in range(total_chunks):
                start = i * self.chunk_size
                end = min((i + 1) * self.chunk_size, len(content))
                chunks.append({
                    "source": path,
                    "chunk_id": i,
                    "content": content[start:end]
                })
        return chunks


def stream_chunks_bytes(path: Path, chunk_size: int, overlap: int) -> Iterable[Tuple[int, int, bytes]]:
    cid = 0
    carry = b""
    with path.open("rb") as f:
        while True:
            need = max(0, chunk_size - len(carry))
            data = f.read(need)
            if not data and not carry:
                break
            chunk = carry + data
            yield cid, f.tell() - len(data) - len(carry), chunk
            cid += 1
            carry = chunk[-overlap:] if overlap > 0 else b""


def stream_chunks_lines(path: Path, lines_per_chunk: int, overlap: int) -> Iterable[Tuple[int, int, List[str]]]:
    cid = 0
    buf: List[str] = []
    with path.open("r", errors="ignore") as f:
        for line in f:
            buf.append(line)
            if len(buf) >= lines_per_chunk:
                yield cid, 0, buf
                cid += 1
                buf = buf[-overlap:] if overlap > 0 else []
        if buf:
            yield cid, 0, buf


def peek_stream(
    files: Iterable[Path],
    query: str,
    regex: bool,
    ignore_case: bool,
    context: int,
    max_results: int,
) -> List[Dict[str, Any]]:
    flags = re.IGNORECASE if ignore_case else 0
    out: List[Dict[str, Any]] = []
    for p in files:
        try:
            text = p.read_text(errors="ignore")
        except Exception:
            continue
        if regex:
            for m in re.finditer(query, text, flags):
                s = max(0, m.start() - context)
                e = min(len(text), m.end() + context)
                before = text[s:m.start()]
                after = text[m.end():e]
                line = text.count("\n", 0, m.start()) + 1
                col = m.start() - text.rfind("\n", 0, m.start())
                out.append({
                    "file": str(p),
                    "line": line,
                    "col": col,
                    "match": m.group(0),
                    "before": before,
                    "after": after,
                })
                if len(out) >= max_results:
                    return out
        else:
            hay = text if not ignore_case else text.lower()
            needle = query if not ignore_case else query.lower()
            start = 0
            while True:
                idx = hay.find(needle, start)
                if idx == -1:
                    break
                s = max(0, idx - context)
                e = min(len(text), idx + len(query) + context)
                before = text[s:idx]
                after = text[idx + len(query):e]
                line = text.count("\n", 0, idx) + 1
                col = idx - text.rfind("\n", 0, idx)
                out.append({
                    "file": str(p),
                    "line": line,
                    "col": col,
                    "match": text[idx:idx + len(query)],
                    "before": before,
                    "after": after,
                })
                if len(out) >= max_results:
                    return out
                start = idx + 1
        if len(out) >= max_results:
            break
    return out


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="RLM Engine (streaming-first)")
    subparsers = parser.add_subparsers(dest="command")

    # scan
    scan = subparsers.add_parser("scan")
    scan.add_argument("--path", default=".")
    scan.add_argument("--include", action="append", default=[], help="Glob to include; repeatable")
    scan.add_argument("--exclude", action="append", default=[], help="Glob to exclude; repeatable")
    scan.add_argument("--max-bytes-per-file", type=int, default=50 * 1024 * 1024)
    scan.add_argument("--include-binary", action="store_true")
    scan.add_argument("--dry-run", action="store_true")

    # peek
    peek = subparsers.add_parser("peek")
    peek.add_argument("query")
    peek.add_argument("--path", default=".")
    peek.add_argument("--include", action="append", default=[], help="Glob to include; repeatable")
    peek.add_argument("--exclude", action="append", default=[], help="Glob to exclude; repeatable")
    peek.add_argument("--max-bytes-per-file", type=int, default=50 * 1024 * 1024)
    peek.add_argument("--include-binary", action="store_true")
    peek.add_argument("--regex", action="store_true")
    peek.add_argument("--ignore-case", action="store_true")
    peek.add_argument("--context", type=int, default=200)
    peek.add_argument("--max-results", type=int, default=50)

    # chunk
    chunk = subparsers.add_parser("chunk")
    chunk.add_argument("--path", default=".")
    chunk.add_argument("--pattern", default="**/*")
    chunk.add_argument("--include", action="append", default=[], help="Glob to include; repeatable")
    chunk.add_argument("--exclude", action="append", default=[], help="Glob to exclude; repeatable")
    chunk.add_argument("--max-bytes-per-file", type=int, default=50 * 1024 * 1024)
    chunk.add_argument("--include-binary", action="store_true")
    chunk.add_argument("--chunk-size", type=int, default=8192)
    chunk.add_argument("--overlap", type=int, default=512)
    chunk.add_argument("--by-lines", type=int, default=0, help="0=bytes mode; N=lines per chunk")
    chunk.add_argument("--jsonl", action="store_true")
    chunk.add_argument("--dry-run", action="store_true")

    args = parser.parse_args()

    if args.command == "scan":
        includes = args.include or []
        excludes = (args.exclude or []) + DEFAULT_EXCLUDES
        root = Path(args.path)
        files = list(iter_target_files(root, includes, excludes, args.max_bytes_per_file, args.include_binary))
        if args.dry_run:
            summary = {
                "path": str(root),
                "files": len(files),
            }
            print(json.dumps(summary, indent=2))
        else:
            total = 0
            for p in files:
                try:
                    total += p.stat().st_size
                except Exception:
                    pass
            print(json.dumps({"files": len(files), "total_bytes": total}, indent=2))

    elif args.command == "peek":
        includes = args.include or []
        excludes = (args.exclude or []) + DEFAULT_EXCLUDES
        root = Path(args.path)
        files = iter_target_files(root, includes, excludes, args.max_bytes_per_file, args.include_binary)
        results = peek_stream(files, args.query, args.regex, args.ignore_case, args.context, args.max_results)
        print(json.dumps(results, indent=2))

    elif args.command == "chunk":
        includes = args.include if args.include else ([args.pattern] if args.pattern else [])
        excludes = (args.exclude or []) + DEFAULT_EXCLUDES
        root = Path(args.path)
        files = list(iter_target_files(root, includes, excludes, args.max_bytes_per_file, args.include_binary))
        if args.dry_run:
            est = []
            for p in files:
                try:
                    size = p.stat().st_size
                except Exception:
                    size = 0
                if args.by_lines > 0:
                    est.append({"file": str(p), "chunks_estimate": None})
                else:
                    chunks = math.ceil(size / max(1, args.chunk_size - max(0, args.overlap)))
                    est.append({"file": str(p), "chunks_estimate": chunks})
            print(json.dumps({"files": len(files), "estimates": est}, indent=2))
        else:
            if args.jsonl:
                for p in files:
                    if args.by_lines > 0:
                        for cid, _, lines in stream_chunks_lines(p, args.by_lines, args.overlap):
                            rec = {
                                "source": str(p),
                                "chunk_id": cid,
                                "line_mode": True,
                                "line_count": len(lines),
                                "overlap": args.overlap,
                                "content": "".join(lines),
                            }
                            print(json.dumps(rec))
                    else:
                        for cid, offset, data in stream_chunks_bytes(p, args.chunk_size, args.overlap):
                            rec = {
                                "source": str(p),
                                "chunk_id": cid,
                                "offset_bytes": max(0, offset),
                                "chunk_size_bytes": len(data),
                                "overlap_bytes": args.overlap,
                                "content": data.decode(errors="ignore"),
                            }
                            print(json.dumps(rec))
            else:
                out: List[Dict[str, Any]] = []
                for p in files:
                    if args.by_lines > 0:
                        for cid, _, lines in stream_chunks_lines(p, args.by_lines, args.overlap):
                            out.append({
                                "source": str(p),
                                "chunk_id": cid,
                                "line_mode": True,
                                "line_count": len(lines),
                                "overlap": args.overlap,
                                "content": "".join(lines),
                            })
                    else:
                        for cid, offset, data in stream_chunks_bytes(p, args.chunk_size, args.overlap):
                            out.append({
                                "source": str(p),
                                "chunk_id": cid,
                                "offset_bytes": max(0, offset),
                                "chunk_size_bytes": len(data),
                                "overlap_bytes": args.overlap,
                                "content": data.decode(errors="ignore"),
                            })
                print(json.dumps(out))
