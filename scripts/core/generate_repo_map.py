#!/usr/bin/env python3
"""Zero-Dependency Repository Process, Dependency, Lineage, Operational & Delta Mapper (v4 - Single File)."""

from __future__ import annotations

import ast
import datetime
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = ROOT / "scripts"
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
INDEX_HTML = ROOT / "index.html"
OUTPUT_MAP = ROOT / "REPO_MAP.md"

AEDT = datetime.timezone(datetime.timedelta(hours=11))

ARTIFACT_EXTS = (".json", ".txt", ".xml", ".md", ".csv", ".html", ".mp4", ".png")
IGNORED_DIRS = {".git", ".github", "__pycache__", "node_modules", ".venv", "venv"}
OPENROUTER_MODELS = (
    "openrouter/free",
    "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
)
OPENROUTER_MAX_TOKENS = 450
MIN_VALID_SUMMARY_LEN = 25

HTML_HUB_CANDIDATES = (
    "index.html",
    "sovereign/index.html",
    "DistributionPlatforms/index.html",
    "wiki/index.html",
    "partners/index.html",
)

KNOWN_TRACKED_ARTIFACTS = (
    "tools/registry.json",
    "validated_demand.json",
    "posted_history.json",
    "reel_metadata.json",
    "sitemap.xml",
    "robots.txt",
    "ResearchFactory/latest_research.md",
    "latest_blogger.md",
)

RUNTIME_NON_SECRET_ENVS = {
    "GITHUB_REPOSITORY",
    "GITHUB_STEP_SUMMARY",
    "GITHUB_REF_NAME",
    "REEL_DESIGN",
    "REEL_HOOK_STYLE",
    "REEL_TTS_VOICE",
    "RESEARCH_BATCH_SIZE",
    "RESEARCH_TOPIC",
}


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def get_git_provenance(rel_path: str) -> dict[str, Any]:
    try:
        log_out = subprocess.check_output(
            ["git", "log", "--follow", "--format=%ad|%s", "--date=iso-strict", "--", rel_path],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if not log_out:
            return {"origin": "untracked", "modified": "—", "commits": 0, "note": "Not yet committed"}
        lines = log_out.splitlines()
        commits = len(lines)
        latest_raw, latest_msg = lines[0].split("|", 1)
        oldest_raw, _ = lines[-1].split("|", 1)

        latest_dt = datetime.datetime.fromisoformat(latest_raw).astimezone(AEDT)
        oldest_dt = datetime.datetime.fromisoformat(oldest_raw).astimezone(AEDT)
        note = latest_msg.strip()
        if len(note) > 58:
            note = note[:55] + "…"
        return {
            "origin": oldest_dt.strftime("%Y-%m-%d"),
            "modified": latest_dt.strftime("%Y-%m-%d %H:%M"),
            "commits": commits,
            "note": note,
        }
    except Exception:
        return {"origin": "—", "modified": "—", "commits": 0, "note": "Git unavailable"}


def _cron_utc_to_aedt(cron_expr: str) -> str:
    parts = cron_expr.strip().split()
    if len(parts) != 5:
        return cron_expr
    minute_s, hour_s, dom_s, mon_s, dow_s = parts
    if not minute_s.isdigit():
        return f"{cron_expr} UTC"
    minute = int(minute_s)

    if hour_s == "*":
        return f"Hourly :{minute:02d} AEDT"
    if hour_s.startswith("*/") and hour_s[2:].isdigit():
        step = int(hour_s[2:])
        return f"Every {step}h at :{minute:02d} AEDT"
    if all(h.isdigit() for h in hour_s.split(",")):
        aedt_times = []
        for h_str in hour_s.split(","):
            total_h = int(h_str) + 11
            day_shift = " (+1d)" if total_h >= 24 else ""
            aedt_h = total_h % 24
            aedt_times.append(f"{aedt_h:02d}:{minute:02d}{day_shift}")
        suffix = "" if (dom_s == "*" and mon_s == "*" and dow_s == "*") else f" [{dom_s} {mon_s} {dow_s}]"
        return ", ".join(aedt_times) + f" AEDT{suffix}"
    return f"{cron_expr} UTC"


def _extract_str_literals(node: ast.AST, var_paths: dict[str, str] | None = None) -> list[str]:
    vals: list[str] = []
    vp = var_paths or {}

    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        vals.append(node.value)
    elif isinstance(node, ast.Name):
        if node.id in vp:
            vals.append(vp[node.id])
    elif isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            else:
                parts.append("<dynamic>")
        vals.append("".join(parts))
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _extract_str_literals(node.left, vp)
        right = _extract_str_literals(node.right, vp)
        if left and right:
            for l_str in left:
                for r_str in right:
                    l_clean = l_str.strip("/")
                    r_clean = r_str.lstrip("/")
                    combined = f"{l_clean}/{r_clean}" if l_clean else r_clean
                    vals.append(combined)
        elif right:
            for r_str in right:
                if r_str:
                    vals.append(f"<dynamic>/{r_str.lstrip('/')}")
    elif isinstance(node, ast.Call):
        func_attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
        func_id = node.func.id if isinstance(node.func, ast.Name) else ""
        if func_id == "Path":
            if node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.Name) and arg0.id == "__file__":
                    vals.append("__FILE__")
                else:
                    vals.extend(_extract_str_literals(arg0, vp))
        elif func_attr == "join" and isinstance(node.func, ast.Attribute):
            # os.path.join(a, b, ...)
            if isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "path":
                segs: list[str] = []
                for arg in node.args:
                    resolved = _extract_str_literals(arg, vp)
                    segs.append(resolved[0] if resolved else "<dynamic>")
                joined = "/".join(s.strip("/") for s in segs if s != "")
                if joined:
                    vals.append(joined)
        elif func_attr == "resolve" and isinstance(node.func, ast.Attribute):
            vals.extend(_extract_str_literals(node.func.value, vp))
    elif isinstance(node, ast.Subscript):
        # Handle Path(__file__).resolve().parents[N]
        if isinstance(node.value, ast.Attribute) and node.value.attr == "parents":
            inner = _extract_str_literals(node.value.value, vp)
            if "__FILE__" in inner:
                vals.append("__REPO_ANCHOR__")
    elif isinstance(node, ast.Attribute):
        if node.attr == "parent":
            inner = _extract_str_literals(node.value, vp)
            if "__FILE__" in inner:
                vals.append("__SCRIPT_DIR__")

    return vals


class PyFileAnalyzer(ast.NodeVisitor):
    def __init__(self, rel_path: str, source: str):
        self.rel_path = rel_path
        self.source = source
        self.docstring = ""
        self.imports: set[str] = set()
        self.env_vars: set[str] = set()
        self.apis: set[str] = set()
        self.inputs: set[str] = set()
        self.outputs: set[str] = set()
        self.signatures: list[str] = []
        self.var_paths: dict[str, str] = {}

        parent_dir = Path(rel_path).parent.as_posix()
        self._script_dir = "" if parent_dir == "." else parent_dir

    def analyze(self) -> None:
        tree = ast.parse(self.source, filename=self.rel_path)
        raw_doc = ast.get_docstring(tree)
        if raw_doc:
            self.docstring = " ".join(raw_doc.strip().splitlines()[0].split())
        self.visit(tree)

    def _normalize_var_literal(self, raw: str) -> str:
        if raw == "__REPO_ANCHOR__":
            return ""
        if raw == "__SCRIPT_DIR__":
            return self._script_dir
        return raw

    def _classify_artifact(self, candidate: str) -> str | None:
        if (
            not candidate
            or re.search(r"[\r\n\s]", candidate)
            or "\\n" in candidate
            or "\\r" in candidate
        ):
            return None
        clean = candidate.strip().lstrip("./")
        if (
            not clean
            or len(clean) > 180
            or clean.startswith(("http://", "https://", "__"))
            or "<dynamic>" in clean
        ):
            return None
        if any(ch in clean for ch in ("*", ":")):
            return None
        base = clean.split("/")[-1]
        if any(base.endswith(ext) for ext in ARTIFACT_EXTS) or "registry" in base or "manifest" in base:
            return clean
        return None

    def visit_Assign(self, node: ast.Assign) -> None:
        strs = _extract_str_literals(node.value, self.var_paths)
        if strs:
            norm_val = self._normalize_var_literal(strs[0])
            for t in node.targets:
                if isinstance(t, ast.Name):
                    self.var_paths[t.id] = norm_val
        self.generic_visit(node)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None and isinstance(node.target, ast.Name):
            strs = _extract_str_literals(node.value, self.var_paths)
            if strs:
                self.var_paths[node.target.id] = self._normalize_var_literal(strs[0])
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.add(alias.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            self.imports.add(node.module)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.signatures.append(f"class {node.name}")
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        args = [a.arg for a in node.args.args if a.arg != "self"]
        self.signatures.append(f"{node.name}({', '.join(args)})")
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        args = [a.arg for a in node.args.args if a.arg != "self"]
        self.signatures.append(f"async {node.name}({', '.join(args)})")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        func_name = ""
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            func_name = node.func.attr

        if func_name in ("getenv", "get") and node.args:
            for s in _extract_str_literals(node.args[0], self.var_paths):
                if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", s):
                    self.env_vars.add(s)

        if func_name == "open" and node.args:
            mode = "r"
            if len(node.args) > 1:
                m_vals = _extract_str_literals(node.args[1], self.var_paths)
                if m_vals:
                    mode = m_vals[0]
            for kw in node.keywords:
                if kw.arg == "mode":
                    m_vals = _extract_str_literals(kw.value, self.var_paths)
                    if m_vals:
                        mode = m_vals[0]
            for t in self._resolve_arg_paths(node.args[0]):
                if any(ch in mode for ch in ("w", "a", "x")):
                    self.outputs.add(t)
                else:
                    self.inputs.add(t)

        if func_name in ("read_text", "read_bytes") and isinstance(node.func, ast.Attribute):
            for t in self._resolve_arg_paths(node.func.value):
                self.inputs.add(t)
        elif func_name in ("write_text", "write_bytes") and isinstance(node.func, ast.Attribute):
            for t in self._resolve_arg_paths(node.func.value):
                self.outputs.add(t)

        if any(k in func_name.lower() for k in ("write", "save", "dump", "export", "guarded_write")):
            for arg in node.args:
                for t in self._resolve_arg_paths(arg):
                    self.outputs.add(t)
        elif any(k in func_name.lower() for k in ("load", "read", "parse", "fetch")):
            for arg in node.args:
                for t in self._resolve_arg_paths(arg):
                    self.inputs.add(t)

        self.generic_visit(node)

    def _resolve_arg_paths(self, expr: ast.AST) -> list[str]:
        found: list[str] = []
        if isinstance(expr, ast.Name) and expr.id in self.var_paths:
            art = self._classify_artifact(self.var_paths[expr.id])
            if art:
                found.append(art)
        for s in _extract_str_literals(expr, self.var_paths):
            art = self._classify_artifact(s)
            if art:
                found.append(art)
        return found

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if isinstance(node.value, ast.Attribute) and node.value.attr == "environ":
            for s in _extract_str_literals(node.slice, self.var_paths):
                if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", s):
                    self.env_vars.add(s)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            m = re.search(r"https?://([a-zA-Z0-9.-]+)", node.value)
            if m:
                domain = m.group(1)
                if not domain.endswith(("example.com", "w3.org", "schema.org")):
                    self.apis.add(domain)


class HTMLHubAnalyzer(HTMLParser):
    def __init__(self, rel_path: str):
        super().__init__()
        self.rel_path = rel_path
        self.base_dir = Path(rel_path).parent
        self.internal_routes: set[str] = set()
        self.external_links: set[str] = set()
        self.controls: set[str] = set()
        self.has_storage = False
        self.js_funcs: set[str] = set()
        self.fetched_artifacts: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = dict(attrs)
        href = attr_dict.get("href", "") or ""
        if href:
            if href.startswith(("http://", "https://")):
                self.external_links.add(href)
            elif not href.startswith(("#", "mailto:", "javascript:", "${")):
                self.internal_routes.add(href)
        if tag in ("input", "select", "textarea", "button"):
            el_id = attr_dict.get("id")
            if el_id:
                self.controls.add(f"{tag}#{el_id}")

    def analyze_script_content(self, html_src: str) -> None:
        self.has_storage = bool(re.search(r"localStorage|sessionStorage|URLSearchParams", html_src))
        self.js_funcs = set(re.findall(r"function\s+([a-zA-Z0-9_]+)\s*\(", html_src))

        fetch_calls = re.findall(
            r"(?:fetch|fetchJsonSafe|fetchTextSafe)\(\s*['\"]([^'\"]+)['\"]",
            html_src,
        )
        for target in fetch_calls:
            if target.startswith(("http://", "https://", "${")):
                continue
            try:
                resolved = Path(os.path.normpath((self.base_dir / target).as_posix())).as_posix()
                resolved = resolved.lstrip("./")
                if resolved and not resolved.startswith(".."):
                    self.fetched_artifacts.add(resolved)
            except Exception:
                continue


def parse_workflows() -> list[dict[str, Any]]:
    workflows: list[dict[str, Any]] = []
    if not WORKFLOWS_DIR.exists():
        return workflows
    for yml_path in sorted(WORKFLOWS_DIR.glob("*.y*ml")):
        text = yml_path.read_text(encoding="utf-8", errors="replace")
        rel = yml_path.relative_to(ROOT).as_posix()

        triggers: list[str] = []
        crons = re.findall(r"-\s*cron:\s*['\"]([^'\"]+)['\"]", text)
        if crons:
            triggers.append(f"cron({', '.join(crons)})")
        if "workflow_dispatch" in text:
            triggers.append("manual")
        if re.search(r"^\s*push\s*:", text, re.MULTILINE):
            triggers.append("push")

        py_targets = re.findall(r"python3?\s+([^\s'\"&|;]+\.py)", text)
        secrets = sorted(set(re.findall(r"secrets\.([A-Z0-9_]+)", text)))
        has_shell = bool(re.search(r"^\s*run\s*:", text, re.MULTILINE)) and not py_targets
        aedt_crons = [_cron_utc_to_aedt(c) for c in crons]

        workflows.append(
            {
                "path": rel,
                "name": yml_path.name,
                "trigger": ", ".join(triggers) if triggers else "—",
                "crons_utc": crons,
                "crons_aedt": aedt_crons,
                "executes": list(dict.fromkeys(py_targets)),
                "secrets": secrets,
                "shell_only": has_shell,
            }
        )
    return workflows


def _is_valid_summary(text: str) -> bool:
    s = text.strip()
    if len(s) < MIN_VALID_SUMMARY_LEN:
        return False
    if any(bad in s for bad in ("<!--", "-->", "<think>", "</think>")):
        return False
    return s.endswith((".", "!", "?"))


def load_cached_summaries(
    map_path: Path,
) -> tuple[dict[str, tuple[str, str]], dict[str, tuple[int, str]]]:
    by_hash: dict[str, tuple[str, str]] = {}
    by_lines: dict[str, tuple[int, str]] = {}
    if not map_path.exists():
        return by_hash, by_lines

    heading_re = re.compile(
        r"^### `([^`]+)` \((\d+) lines\)\s*(?:<!--\s*sha256:([0-9a-fA-F]+)\s*-->)?\s*$"
    )
    purpose_re = re.compile(
        r"^- \*\*Purpose \((?:openrouter|dedup-hash)\):\*\* (.+?)(?:\s*<!--\s*sha256:([0-9a-fA-F]+)\s*-->)?\s*$"
    )

    current_rel: str | None = None
    current_lines: int | None = None
    current_hash: str | None = None

    for line in map_path.read_text(encoding="utf-8", errors="replace").splitlines():
        h_match = heading_re.match(line)
        if h_match:
            current_rel = h_match.group(1)
            current_lines = int(h_match.group(2))
            current_hash = h_match.group(3)
            continue

        if current_rel is not None:
            if line.startswith("## "):
                current_rel = None
                current_lines = None
                current_hash = None
                continue
            p_match = purpose_re.match(line)
            if p_match:
                raw_summary = p_match.group(1).strip()
                inline_hash = p_match.group(2) or current_hash
                cleaned_summary = re.sub(r"\s*<!--.*?-->", "", raw_summary).strip()
                if _is_valid_summary(cleaned_summary):
                    if inline_hash:
                        by_hash[current_rel] = (inline_hash.lower(), cleaned_summary)
                    elif current_lines is not None:
                        by_lines[current_rel] = (current_lines, cleaned_summary)
                current_rel = None
                current_lines = None
                current_hash = None

    return by_hash, by_lines


def load_previous_map_snapshot(map_path: Path) -> dict[str, Any] | None:
    if not map_path.exists():
        return None
    text = map_path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    snap: dict[str, Any] = {
        "workflows": set(),
        "scripts": {},  # rel -> line_count
        "script_io": {},  # rel -> {"inputs": set, "outputs": set}
        "artifacts": set(),
        "html_hubs": set(),
        "warnings": set(),
    }

    section = ""
    current_script: str | None = None
    heading_re = re.compile(r"^### `([^`]+)` \((\d+) lines\)")
    hub_re = re.compile(r"^### `([^`]+\.html)`")

    for line in lines:
        if line.startswith("## "):
            section = line.lower()
            current_script = None
            continue

        if "health & broken-reference audit" in section and line.startswith("- [!]"):
            snap["warnings"].add(line.strip())
        elif "github actions workflows" in section and line.startswith("| `.github/workflows/"):
            cols = [c.strip().strip("`") for c in line.split("|")[1:-1]]
            if cols:
                snap["workflows"].add(cols[0])
        elif "data lineage" in section and line.startswith("| `"):
            cols = [c.strip().strip("`") for c in line.split("|")[1:-1]]
            if cols:
                snap["artifacts"].add(cols[0])
        elif "python engines & modules" in section:
            m = heading_re.match(line)
            if m:
                current_script = m.group(1)
                snap["scripts"][current_script] = int(m.group(2))
                snap["script_io"][current_script] = {"inputs": set(), "outputs": set()}
            elif current_script and line.startswith("- **Inputs (Reads):**"):
                raw = line.split(":**", 1)[1].strip().strip("`")
                items = {x.strip() for x in raw.split(",") if x.strip() and x.strip() != "—"}
                snap["script_io"][current_script]["inputs"].update(items)
                snap["artifacts"].update(items)
            elif current_script and line.startswith("- **Outputs (Writes):**"):
                raw = line.split(":**", 1)[1].strip().strip("`")
                items = {x.strip() for x in raw.split(",") if x.strip() and x.strip() != "—"}
                snap["script_io"][current_script]["outputs"].update(items)
                snap["artifacts"].update(items)
        elif "root html hub" in section:
            snap["html_hubs"].add("index.html")
        elif "html hubs & command interfaces" in section:
            hm = hub_re.match(line)
            if hm:
                snap["html_hubs"].add(hm.group(1))

    return snap


def summarize_with_openrouter(
    rel_path: str, analyzer: PyFileAnalyzer, source: str, api_key: str
) -> str | None:
    lines = source.splitlines()
    head = "\n".join(lines[:90])
    tail = "\n".join(lines[-50:]) if len(lines) > 90 else ""
    digest = (
        f"File: {rel_path} ({len(lines)} lines)\n"
        f"Imports: {', '.join(sorted(analyzer.imports))}\n"
        f"Env vars: {', '.join(sorted(analyzer.env_vars))}\n"
        f"Inputs: {', '.join(sorted(analyzer.inputs))}\n"
        f"Outputs: {', '.join(sorted(analyzer.outputs))}\n"
        f"APIs: {', '.join(sorted(analyzer.apis))}\n"
        f"Functions: {', '.join(analyzer.signatures[:20])}\n\n"
        f"--- HEAD ---\n{head}\n"
        f"--- TAIL ---\n{tail}"
    )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/samsivaji1297-byte/FMMediaEnterprises-Hub",
        "X-Title": "FMMediaEnterprises Repo Mapper",
    }

    backoff_seconds = 4.0
    for attempt, model_id in enumerate(OPENROUTER_MODELS):
        if attempt > 0:
            time.sleep(backoff_seconds)

        payload = json.dumps(
            {
                "model": model_id,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You are a terse systems architect documenting a Python automation engine. "
                            "Reply in exactly 2 complete plain sentences ending with periods (max 38 words total). "
                            "Sentence 1: exact job this script performs. "
                            "Sentence 2: upstream inputs required and downstream files/APIs mutated. "
                            "No markdown, no bullet points, no filler."
                        ),
                    },
                    {"role": "user", "content": digest},
                ],
                "temperature": 0.1,
                "max_tokens": OPENROUTER_MAX_TOKENS,
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            "https://openrouter.ai/api/v1/chat/completions",
            data=payload,
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                choices = body.get("choices") or []
                if choices:
                    raw = choices[0].get("message", {}).get("content") or ""
                    text = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL)
                    text = re.sub(r"\s+", " ", text).strip()
                    if _is_valid_summary(text):
                        return text
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                return None
            if exc.code == 429 and exc.headers:
                retry_after = exc.headers.get("Retry-After")
                if retry_after:
                    try:
                        backoff_seconds = min(max(float(retry_after), 2.0), 15.0)
                    except ValueError:
                        pass
            continue
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            continue

    return None


def discover_python_files() -> tuple[list[Path], list[Path]]:
    script_files = sorted(SCRIPTS_DIR.rglob("*.py")) if SCRIPTS_DIR.exists() else []
    external_py: list[Path] = []
    for p in sorted(ROOT.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in p.parts):
            continue
        if SCRIPTS_DIR not in p.parents:
            external_py.append(p)
    return script_files, external_py


def discover_html_hubs() -> list[dict[str, Any]]:
    hubs: list[dict[str, Any]] = []
    for rel in HTML_HUB_CANDIDATES:
        p = ROOT / rel
        if not p.exists():
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        analyzer = HTMLHubAnalyzer(rel)
        analyzer.feed(src)
        analyzer.analyze_script_content(src)
        hubs.append(
            {
                "rel": rel,
                "lines": len(src.splitlines()),
                "analyzer": analyzer,
                "git": get_git_provenance(rel),
            }
        )
    return hubs


def audit_root_html(root_analyzer: HTMLHubAnalyzer) -> tuple[list[str], list[str]]:
    broken: list[str] = []
    repo_prefix = f"/{ROOT.name}/"
    for route in sorted(root_analyzer.internal_routes):
        norm = route
        if norm.startswith(repo_prefix):
            norm = norm[len(repo_prefix) :]
        norm = norm.lstrip("./")
        if not norm:
            continue
        target = ROOT / norm
        if not target.exists() and not (target / "index.html").exists():
            broken.append(route)

    unlinked: list[str] = []
    tools_dir = ROOT / "tools"
    if tools_dir.exists():
        linked_norm = {r.lstrip("./") for r in root_analyzer.internal_routes}
        for sub in sorted(tools_dir.iterdir()):
            if sub.is_dir() and (sub / "index.html").exists():
                rel_route = f"tools/{sub.name}/"
                if rel_route not in linked_norm and f"/{rel_route}" not in linked_norm:
                    unlinked.append(f"/{rel_route}")
    return broken, unlinked


def resolve_import_edges(
    imports: set[str],
    known_py_rels: set[str],
    py_by_stem: dict[str, str],
) -> set[str]:
    resolved: set[str] = set()
    for imp in imports:
        mod_path = imp.replace(".", "/") + ".py"
        candidates = (
            mod_path,
            f"scripts/{mod_path}",
            imp.split(".")[0],
            imp.split(".")[-1],
        )
        for cand in candidates:
            if cand in known_py_rels:
                resolved.add(cand)
                break
            if cand in py_by_stem:
                resolved.add(py_by_stem[cand])
                break
    return resolved


def discover_data_artifacts(
    py_records: list[dict[str, Any]],
    html_hubs: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    artifacts: dict[str, dict[str, Any]] = {}

    def ensure_art(rel_path: str) -> dict[str, Any]:
        clean = rel_path.strip().lstrip("./")
        if clean not in artifacts:
            artifacts[clean] = {"writers": set(), "readers": set()}
        return artifacts[clean]

    for subdir in ("data/ledgers", "data/queues"):
        d = ROOT / subdir
        if d.exists():
            for f in sorted(d.glob("*.json")):
                ensure_art(f.relative_to(ROOT).as_posix())

    for known in KNOWN_TRACKED_ARTIFACTS:
        if (ROOT / known).exists():
            ensure_art(known)

    for rec in py_records:
        az: PyFileAnalyzer = rec["analyzer"]
        for out_art in az.outputs:
            ensure_art(out_art)["writers"].add(rec["rel"])
        for in_art in az.inputs:
            ensure_art(in_art)["readers"].add(rec["rel"])

    for hub in html_hubs:
        az_h: HTMLHubAnalyzer = hub["analyzer"]
        for fetched in az_h.fetched_artifacts:
            ensure_art(fetched)["readers"].add(hub["rel"])

    for rel, info in artifacts.items():
        p = ROOT / rel
        if p.exists() and p.is_file():
            stat = p.stat()
            try:
                line_cnt = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
            except OSError:
                line_cnt = 0
            mtime_aedt = datetime.datetime.fromtimestamp(stat.st_mtime, tz=AEDT).strftime(
                "%Y-%m-%d %H:%M AEDT"
            )
            info["exists"] = True
            info["size"] = format_size(stat.st_size)
            info["lines"] = line_cnt
            info["modified"] = mtime_aedt
        else:
            info["exists"] = False
            info["size"] = "—"
            info["lines"] = 0
            info["modified"] = "—"

    return artifacts


def main() -> None:
    now_aedt = datetime.datetime.now(AEDT).strftime("%Y-%m-%d %H:%M AEDT")
    prev_snap = load_previous_map_snapshot(OUTPUT_MAP)
    cached_by_hash, cached_by_lines = load_cached_summaries(OUTPUT_MAP)

    workflows = parse_workflows()
    script_files, external_py = discover_python_files()
    all_py_files = script_files + external_py
    html_hubs = discover_html_hubs()

    seen_hashes: dict[str, str] = {}
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    api_calls_made = 0
    max_api_calls_per_run = 15

    py_records: list[dict[str, Any]] = []
    total_py_lines = 0

    for py_path in all_py_files:
        rel = py_path.relative_to(ROOT).as_posix()
        source = py_path.read_text(encoding="utf-8", errors="replace")
        line_count = len(source.splitlines())
        total_py_lines += line_count
        content_hash = sha256_text(source)

        analyzer = PyFileAnalyzer(rel, source)
        analyzer.analyze()

        purpose = ""
        summary_source = "ast"

        if content_hash in seen_hashes:
            purpose = seen_hashes[content_hash]
            summary_source = "dedup-hash"
        elif rel in cached_by_hash and (
            cached_by_hash[rel][0] == content_hash
            or (len(cached_by_hash[rel][0]) >= 16 and content_hash.startswith(cached_by_hash[rel][0]))
        ):
            purpose = cached_by_hash[rel][1]
            seen_hashes[content_hash] = purpose
            summary_source = "openrouter"
        elif rel in cached_by_lines and cached_by_lines[rel][0] == line_count:
            purpose = cached_by_lines[rel][1]
            seen_hashes[content_hash] = purpose
            summary_source = "openrouter"
        elif openrouter_key and api_calls_made < max_api_calls_per_run:
            if api_calls_made > 0:
                time.sleep(3.5)
            ai_summary = summarize_with_openrouter(rel, analyzer, source, openrouter_key)
            api_calls_made += 1
            if ai_summary:
                purpose = ai_summary
                seen_hashes[content_hash] = ai_summary
                summary_source = "openrouter"

        if not purpose:
            if analyzer.docstring:
                purpose = analyzer.docstring
                summary_source = "docstring"
            else:
                purpose = "—"

        py_records.append(
            {
                "rel": rel,
                "lines": line_count,
                "hash": content_hash,
                "analyzer": analyzer,
                "purpose": purpose,
                "summary_source": summary_source,
                "git": get_git_provenance(rel),
            }
        )

    known_py_rels = {r["rel"] for r in py_records}
    py_by_stem: dict[str, str] = {}
    for rel in sorted(known_py_rels):
        stem = Path(rel).stem
        if stem not in py_by_stem:
            py_by_stem[stem] = rel

    import_graph: dict[str, set[str]] = {}
    for rec in py_records:
        deps = resolve_import_edges(rec["analyzer"].imports, known_py_rels, py_by_stem)
        deps.discard(rec["rel"])
        import_graph[rec["rel"]] = deps

    # Execution & schedule lineage across workflows + transitive imports
    cli_executed_by: dict[str, list[str]] = {}
    script_crons: dict[str, list[str]] = {}
    missing_wf_targets: list[tuple[str, str]] = []

    for wf in workflows:
        for target in wf["executes"]:
            cli_executed_by.setdefault(target, []).append(wf["name"])
            for c_aedt in wf["crons_aedt"]:
                script_crons.setdefault(target, []).append(c_aedt)
            if target not in known_py_rels:
                missing_wf_targets.append((wf["path"], target))

    imported_executed: set[str] = set()
    frontier = list(cli_executed_by.keys())
    while frontier:
        curr = frontier.pop()
        for dep in import_graph.get(curr, set()):
            if dep not in imported_executed and dep not in cli_executed_by:
                imported_executed.add(dep)
                frontier.append(dep)
            if curr in script_crons:
                for c_aedt in script_crons[curr]:
                    if c_aedt not in script_crons.get(dep, []):
                        script_crons.setdefault(dep, []).append(c_aedt)

    orphaned_scripts = sorted(
        r["rel"]
        for r in py_records
        if r["rel"] not in cli_executed_by and r["rel"] not in imported_executed
    )

    artifacts = discover_data_artifacts(py_records, html_hubs)

    broken_links: list[str] = []
    unlinked_tools: list[str] = []
    root_hub = next((h for h in html_hubs if h["rel"] == "index.html"), None)
    if root_hub:
        broken_links, unlinked_tools = audit_root_html(root_hub["analyzer"])

    missing_input_artifacts = sorted(
        art
        for art, info in artifacts.items()
        if info["readers"] and not info["writers"] and not info["exists"]
    )

    # Build Health Warnings list before Delta computation
    health_warnings: list[str] = []
    for wf_path, missing_t in missing_wf_targets:
        health_warnings.append(
            f"- [!] **Missing Workflow Script Target:** `{wf_path}` executes `{missing_t}` (not found in repo)"
        )
    for ext_p in external_py:
        health_warnings.append(
            f"- [!] **Non-`scripts/` Python File:** `{ext_p.relative_to(ROOT).as_posix()}` sits outside `scripts/` (included in scan below)"
        )
    for bl in broken_links:
        health_warnings.append(f"- [!] **Broken Root HTML Link:** `index.html` links to `{bl}` (target not found)")
    for orph in orphaned_scripts:
        health_warnings.append(
            f"- [!] **Orphaned Python Script:** `{orph}` is neither executed by a workflow nor imported by an executed engine"
        )
    for m_art in missing_input_artifacts:
        readers = ", ".join(sorted(artifacts[m_art]["readers"]))
        health_warnings.append(
            f"- [!] **Missing Reader Input (Zero Writers):** `{m_art}` is read by `{readers}` but has no writer and does not exist on disk"
        )

    # Pillar 5: Delta Since Previous Map
    delta_lines: list[str] = []
    if prev_snap is None:
        delta_lines.append("- Baseline map generated (`REPO_MAP.md` had no prior snapshot on disk).")
    else:
        curr_wfs = {wf["path"] for wf in workflows}
        curr_scripts = {r["rel"]: r["lines"] for r in py_records}
        curr_hubs = {h["rel"] for h in html_hubs}
        curr_arts = set(artifacts.keys())
        curr_warns = set(health_warnings)

        appeared_items = (
            [f"workflow `{w}`" for w in sorted(curr_wfs - prev_snap["workflows"])]
            + [f"script `{s}`" for s in sorted(set(curr_scripts) - set(prev_snap["scripts"]))]
            + [f"HTML hub `{h}`" for h in sorted(curr_hubs - prev_snap["html_hubs"])]
            + [f"artifact `{a}`" for a in sorted(curr_arts - prev_snap["artifacts"])]
        )
        disappeared_items = (
            [f"workflow `{w}`" for w in sorted(prev_snap["workflows"] - curr_wfs)]
            + [f"script `{s}`" for s in sorted(set(prev_snap["scripts"]) - set(curr_scripts))]
            + [f"HTML hub `{h}`" for h in sorted(prev_snap["html_hubs"] - curr_hubs)]
            + [f"artifact `{a}`" for a in sorted(prev_snap["artifacts"] - curr_arts)]
        )

        modified_scripts: list[str] = []
        for s_rel in sorted(set(curr_scripts) & set(prev_snap["scripts"])):
            old_l = prev_snap["scripts"][s_rel]
            new_l = curr_scripts[s_rel]
            old_io = prev_snap["script_io"].get(s_rel, {"inputs": set(), "outputs": set()})
            rec_obj = next(r for r in py_records if r["rel"] == s_rel)
            io_changed = (
                old_io["inputs"] != rec_obj["analyzer"].inputs
                or old_io["outputs"] != rec_obj["analyzer"].outputs
            )
            if old_l != new_l or io_changed:
                diff_l = new_l - old_l
                sign = "+" if diff_l > 0 else ""
                io_note = ", I/O edges updated" if io_changed else ""
                modified_scripts.append(f"`{s_rel}` ({old_l}→{new_l} lines, {sign}{diff_l}{io_note})")

        new_warns = sorted(curr_warns - prev_snap["warnings"])
        resolved_warns = sorted(prev_snap["warnings"] - curr_warns)

        if not (appeared_items or disappeared_items or modified_scripts or new_warns or resolved_warns):
            delta_lines.append("- No structural changes detected since previous map.")
        else:
            if appeared_items:
                delta_lines.append(f"- **Appeared ({len(appeared_items)}):** {', '.join(appeared_items[:12])}" + (f" (+{len(appeared_items) - 12} more)" if len(appeared_items) > 12 else ""))
            if disappeared_items:
                delta_lines.append(f"- **Disappeared ({len(disappeared_items)}):** {', '.join(disappeared_items[:12])}" + (f" (+{len(disappeared_items) - 12} more)" if len(disappeared_items) > 12 else ""))
            if modified_scripts:
                delta_lines.append(f"- **Modified Scripts ({len(modified_scripts)}):** {', '.join(modified_scripts[:10])}" + (f" (+{len(modified_scripts) - 10} more)" if len(modified_scripts) > 10 else ""))
            if new_warns:
                delta_lines.append(f"- **New Health Warnings ({len(new_warns)}):** " + "; ".join(w.replace("- [!] ", "") for w in new_warns[:5]))
            if resolved_warns:
                delta_lines.append(f"- **Resolved Health Warnings ({len(resolved_warns)}):** " + "; ".join(w.replace("- [!] ", "") for w in resolved_warns[:5]))

    # Mermaid Graph
    node_ids: dict[str, str] = {}
    mermaid_lines = ["```mermaid", "flowchart LR"]

    def get_node(label: str, shape: str = "rect") -> str:
        if label not in node_ids:
            nid = f"N{len(node_ids)}"
            node_ids[label] = nid
            if shape == "stadium":
                mermaid_lines.append(f'    {nid}(["{label}"])')
            else:
                mermaid_lines.append(f'    {nid}["{label}"]')
        return node_ids[label]

    for wf in workflows:
        wf_label = f"{wf['name']}<br/>({wf['trigger']})"
        wf_nid = get_node(wf_label)
        for target in wf["executes"]:
            t_nid = get_node(target)
            mermaid_lines.append(f"    {wf_nid} --> {t_nid}")

    for rec in py_records:
        src_nid = get_node(rec["rel"])
        az: PyFileAnalyzer = rec["analyzer"]
        for dep in sorted(import_graph.get(rec["rel"], set())):
            imp_nid = get_node(dep)
            mermaid_lines.append(f"    {src_nid} -.->|imports| {imp_nid}")
        for inp in sorted(az.inputs):
            in_nid = get_node(inp, shape="stadium")
            mermaid_lines.append(f"    {in_nid} ==>|reads| {src_nid}")
        for out_art in sorted(az.outputs):
            out_nid = get_node(out_art, shape="stadium")
            mermaid_lines.append(f"    {src_nid} ==>|writes| {out_nid}")

    for hub in html_hubs:
        az_h: HTMLHubAnalyzer = hub["analyzer"]
        if az_h.fetched_artifacts:
            hub_nid = get_node(hub["rel"])
            for fetched in sorted(az_h.fetched_artifacts):
                f_nid = get_node(fetched, shape="stadium")
                mermaid_lines.append(f"    {f_nid} ==>|fetches| {hub_nid}")

    mermaid_lines.append("```")

    root_html_lines = root_hub["lines"] if root_hub else 0

    out: list[str] = [
        "# REPO_MAP.md — Automated System, Flow & Provenance Architecture",
        (
            f"> Auto-generated on `{now_aedt}` | **{len(workflows)}** Workflows | "
            f"**{len(py_records)}** Python Scripts (`{total_py_lines:,}` lines) | "
            f"**{len(html_hubs)}** HTML Hubs | Root HTML: `{root_html_lines:,}` lines"
        ),
        "",
        "## 0. Map Authority & Blind-Spot Boundaries",
        "- **Verified (100% Deterministic):** Workflow cron/manual triggers (UTC + AEDT), `python` CLI targets, direct & transitive module imports, AST-resolved `Path` & `open()` I/O, HTML `fetch()` bindings, Git provenance (`fetch-depth: 0`), and root HTML broken-route checks.",
        "- **Inferred (Verify Before Major Refactors):** AI purpose summaries (`openrouter/free` / fallback `:free`) and helper-wrapped dynamic writes.",
        "- **Static Blind Spots:** Shell-only workflow steps (`curl`, `git`, inline `python - <<`), dynamically interpolated slug folders (`tools/<slug>/`), and live API token/rate-limit health.",
        "",
        "## 1. Delta Since Previous Map",
        *delta_lines,
        "",
        "## 2. Health & Broken-Reference Audit",
    ]

    if health_warnings:
        out.extend(health_warnings)
    if unlinked_tools:
        preview = ", ".join(f"`{u}`" for u in unlinked_tools[:10])
        more = f" (+{len(unlinked_tools) - 10} more)" if len(unlinked_tools) > 10 else ""
        out.append(f"- **Pages Not Linked in Root `index.html` ({len(unlinked_tools)}):** {preview}{more}")
    if not health_warnings and not unlinked_tools:
        out.append("- All workflow targets, Python paths, artifact lineage, and root HTML routes verified clean.")

    out.extend(
        [
            "",
            "## 3. GitHub Actions Workflows (`.github/workflows/`)",
            "| Workflow | Trigger | Executes | Secrets Used |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )

    for wf in workflows:
        exec_str = (
            ", ".join(f"`{e}`" for e in wf["executes"])
            if wf["executes"]
            else ("*(shell/inline)*" if wf["shell_only"] else "—")
        )
        sec_str = ", ".join(f"`{s}`" for s in wf["secrets"]) if wf["secrets"] else "—"
        out.append(f"| `{wf['path']}` | {wf['trigger']} | {exec_str} | {sec_str} |")

    # Pillar 2: Operational Status Matrix
    out.extend(
        [
            "",
            "## 4. Operational Status Matrix",
            "| Component | Type | Implemented | Scheduled (UTC / AEDT) | Executed | Verified |",
            "| :--- | :---: | :---: | :--- | :---: | :--- |",
        ]
    )

    for wf in workflows:
        sched = (
            f"YES (`{', '.join(wf['crons_utc'])}` → {', '.join(wf['crons_aedt'])})"
            if wf["crons_utc"]
            else "No (manual/push)"
        )
        missing_targets = [t for t in wf["executes"] if t not in known_py_rels]
        ver = f"WARN (missing `{missing_targets[0]}`)" if missing_targets else "YES"
        out.append(f"| `{wf['path']}` | Workflow | YES | {sched} | YES | {ver} |")

    for rec in py_records:
        rel = rec["rel"]
        az = rec["analyzer"]
        if rel in cli_executed_by:
            exec_state = f"YES (CLI: {', '.join(cli_executed_by[rel])})"
        elif rel in imported_executed:
            exec_state = "YES (Imported)"
        else:
            exec_state = "NO (Orphaned)"

        sched_list = script_crons.get(rel, [])
        sched_state = ", ".join(sched_list) if sched_list else "No (manual/on-demand)"

        issues: list[str] = []
        if rec["git"]["commits"] == 0:
            issues.append("uncommitted")
        missing_in = [i for i in az.inputs if i in missing_input_artifacts]
        if missing_in:
            issues.append(f"missing input `{missing_in[0]}`")
        if rel not in cli_executed_by and rel not in imported_executed:
            issues.append("unreferenced")
        ver_state = f"WARN ({', '.join(issues)})" if issues else "YES"
        out.append(f"| `{rel}` | Python | YES | {sched_state} | {exec_state} | {ver_state} |")

    out.extend(
        [
            "",
            "## 5. End-to-End Execution & Data Flow",
            *mermaid_lines,
            "",
            "## 6. Data Lineage & Artifact Inventory",
            "| Artifact | On Disk | Size / Lines | Modified (AEDT) | Writers (Producers) | Readers (Consumers) | Health |",
            "| :--- | :---: | :---: | :---: | :--- | :--- | :--- |",
        ]
    )

    for art_rel in sorted(artifacts):
        info = artifacts[art_rel]
        disk_str = "YES" if info["exists"] else "NO"
        sz_str = f"{info['size']} / {info['lines']}L" if info["exists"] else "—"
        writers_str = ", ".join(f"`{w}`" for w in sorted(info["writers"])) or "—"
        readers_str = ", ".join(f"`{r}`" for r in sorted(info["readers"])) or "—"
        if art_rel in missing_input_artifacts:
            health = "WARN (Missing reader input)"
        elif info["writers"] and not info["exists"]:
            health = "Pending first run"
        elif info["exists"] and not info["readers"] and not info["writers"]:
            health = "Static / Unreferenced"
        else:
            health = "OK"
        out.append(
            f"| `{art_rel}` | {disk_str} | {sz_str} | {info['modified']} | {writers_str} | {readers_str} | {health} |"
        )

    # Pillar 4: Integration & Dependency Health
    router_users = sorted(r["rel"] for r in py_records if "scripts/core/llm_router.py" in import_graph.get(r["rel"], set()))
    facade_users = sorted(r["rel"] for r in py_records if "scripts/config.py" in import_graph.get(r["rel"], set()))
    direct_llm_users = sorted(
        r["rel"]
        for r in py_records
        if (
            any(d in r["analyzer"].apis for d in ("openrouter.ai", "api.groq.com"))
            or any(m in r["analyzer"].imports for m in ("google.genai", "groq"))
        )
        and r["rel"] not in ("scripts/core/llm_router.py", "scripts/config.py")
        and r["rel"] not in router_users
        and r["rel"] not in facade_users
    )

    domain_consumers: dict[str, set[str]] = {}
    for rec in py_records:
        for dom in rec["analyzer"].apis:
            domain_consumers.setdefault(dom, set()).add(rec["rel"])

    wf_secrets_map: dict[str, set[str]] = {}
    for wf in workflows:
        for sec in wf["secrets"]:
            wf_secrets_map.setdefault(sec, set()).add(wf["name"])

    py_env_map: dict[str, set[str]] = {}
    for rec in py_records:
        for env_var in rec["analyzer"].env_vars:
            py_env_map.setdefault(env_var, set()).add(rec["rel"])

    out.extend(
        [
            "",
            "## 7. Integration & Dependency Health",
            "### LLM Providers & Router Usage",
            f"- **Unified Router (`scripts/core/llm_router.py`):** {', '.join(f'`{s}`' for s in router_users) or '—'}",
            f"- **Legacy Telemetry Facade (`scripts/config.py`):** {', '.join(f'`{s}`' for s in facade_users) or '—'}",
            f"- **Direct Provider Calls (Bypassing Router):** {', '.join(f'`{s}`' for s in direct_llm_users) or 'None'}",
            "",
            "### External Services & API Domains",
            "| Domain | Consuming Scripts |",
            "| :--- | :--- |",
        ]
    )
    for dom in sorted(domain_consumers):
        cons = ", ".join(f"`{c}`" for c in sorted(domain_consumers[dom]))
        out.append(f"| `{dom}` | {cons} |")

    out.extend(
        [
            "",
            "### Secret & Env Surface Area",
            "| Variable / Secret | Workflow Secrets | Python Consumers (`os.getenv` / `environ`) | Status |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    all_vars = sorted(set(wf_secrets_map.keys()) | set(py_env_map.keys()))
    for var in all_vars:
        wfs = ", ".join(f"`{w}`" for w in sorted(wf_secrets_map.get(var, set()))) or "—"
        pys = ", ".join(f"`{p}`" for p in sorted(py_env_map.get(var, set()))) or "—"
        in_wf = var in wf_secrets_map
        in_py = var in py_env_map
        if in_wf and in_py:
            status = "Configured & Consumed"
        elif in_wf and not in_py:
            status = "Workflow-only (shell or unused in Python)"
        elif var in RUNTIME_NON_SECRET_ENVS:
            status = "Runtime / Optional Env"
        else:
            status = "WARN (Code env missing from workflow secrets)"
        out.append(f"| `{var}` | {wfs} | {pys} | {status} |")

    out.extend(
        [
            "",
            "## 8. File Provenance & Evolution Matrix (`git log`)",
            "| File | Originated | Last Modified (AEDT) | Commits | Latest Commit Note |",
            "| :--- | :---: | :---: | :---: | :--- |",
        ]
    )

    provenance_targets = (
        [(wf["path"], get_git_provenance(wf["path"])) for wf in workflows]
        + [(r["rel"], r["git"]) for r in py_records]
        + [(h["rel"], h["git"]) for h in html_hubs]
    )
    for fpath, g in provenance_targets:
        out.append(f"| `{fpath}` | {g['origin']} | {g['modified']} | {g['commits']} | {g['note']} |")

    out.extend(
        [
            "",
            "## 9. Python Engines & Modules (Full Repo Scan)",
        ]
    )

    for rec in py_records:
        az = rec["analyzer"]
        out.append(f"### `{rec['rel']}` ({rec['lines']} lines)")
        hash_comment = f" <!-- sha256:{rec['hash']} -->" if rec["summary_source"] in ("openrouter", "dedup-hash") else ""
        out.append(f"- **Purpose ({rec['summary_source']}):** {rec['purpose']}{hash_comment}")
        if az.imports:
            out.append(f"- **Imports:** `{', '.join(sorted(az.imports))}`")
        if az.inputs:
            out.append(f"- **Inputs (Reads):** `{', '.join(sorted(az.inputs))}`")
        if az.outputs:
            out.append(f"- **Outputs (Writes):** `{', '.join(sorted(az.outputs))}`")
        if az.apis:
            out.append(f"- **External APIs:** `{', '.join(sorted(az.apis))}`")
        if az.env_vars:
            out.append(f"- **Env / Secrets:** `{', '.join(sorted(az.env_vars))}`")
        if az.signatures:
            sig_list = az.signatures[:12]
            suffix = " ..." if len(az.signatures) > 12 else ""
            out.append(f"- **Signatures:** `{', '.join(sig_list)}`{suffix}")
        out.append("")

    if html_hubs:
        out.extend(["## 10. HTML Hubs & Command Interfaces"])
        for hub in html_hubs:
            az_h = hub["analyzer"]
            out.extend(
                [
                    f"### `{hub['rel']}` ({hub['lines']} lines)",
                    f"- **Client Storage/Query:** {'Yes' if az_h.has_storage else 'No'}",
                    f"- **Fetched Artifacts ({len(az_h.fetched_artifacts)}):** {', '.join(f'`{f}`' for f in sorted(az_h.fetched_artifacts)) or '—'}",
                    f"- **Internal Routes ({len(az_h.internal_routes)}):** {', '.join(f'`{r}`' for r in sorted(az_h.internal_routes)) or '—'}",
                    f"- **External Destinations ({len(az_h.external_links)}):** {', '.join(f'`{r}`' for r in sorted(az_h.external_links)) or '—'}",
                    f"- **Interactive Inputs/Controls:** {', '.join(f'`{c}`' for c in sorted(az_h.controls)) or '—'}",
                    f"- **JS Functions:** `{', '.join(sorted(az_h.js_funcs)) or '—'}`",
                    "",
                ]
            )

    OUTPUT_MAP.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    print(f"[REPO_MAP] Generated {OUTPUT_MAP.name} | AI calls made: {api_calls_made}")


if __name__ == "__main__":
    main()
