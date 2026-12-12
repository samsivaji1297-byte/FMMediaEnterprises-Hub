#!/usr/bin/env python3
"""Zero-Dependency Repository Process, Dependency, Git Provenance & AI Summary Mapper (v3 - Single File)."""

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


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def get_git_provenance(rel_path: str) -> dict:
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


def _extract_str_literals(node: ast.AST) -> list[str]:
    vals = []
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        vals.append(node.value)
    elif isinstance(node, ast.JoinedStr):
        parts = []
        for v in node.values:
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                parts.append(v.value)
            else:
                parts.append("<dynamic>")
        vals.append("".join(parts))
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _extract_str_literals(node.left)
        right = _extract_str_literals(node.right)
        for l_str in left or [""]:
            for r_str in right or [""]:
                combined = f"{l_str.rstrip('/')}/{r_str.lstrip('/')}" if l_str else r_str
                vals.append(combined)
    return vals


class PyFileAnalyzer(ast.NodeVisitor):
    def __init__(self, rel_path: str, source: str):
        self.rel_path = rel_path
        self.source = source
        self.docstring = ""
        self.imports = set()
        self.env_vars = set()
        self.apis = set()
        self.inputs = set()
        self.outputs = set()
        self.signatures = []
        self.var_paths: dict[str, str] = {}

    def analyze(self) -> None:
        tree = ast.parse(self.source, filename=self.rel_path)
        raw_doc = ast.get_docstring(tree)
        if raw_doc:
            self.docstring = " ".join(raw_doc.strip().splitlines()[0].split())
        self.visit(tree)

    def _classify_artifact(self, candidate: str) -> str | None:
        if (
            not candidate
            or re.search(r"[\r\n\s]", candidate)
            or "\\n" in candidate
            or "\\r" in candidate
        ):
            return None
        clean = candidate.strip().lstrip("./")
        if not clean or len(clean) > 180 or clean.startswith(("http://", "https://", "<dynamic>")):
            return None
        if any(ch in clean for ch in ("*", ":")):
            return None
        base = clean.split("/")[-1]
        if any(base.endswith(ext) for ext in ARTIFACT_EXTS) or "registry" in base or "manifest" in base:
            return clean
        return None

    def visit_Assign(self, node: ast.Assign) -> None:
        strs = _extract_str_literals(node.value)
        if strs:
            for t in node.targets:
                if isinstance(t, ast.Name):
                    self.var_paths[t.id] = strs[0]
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
            for s in _extract_str_literals(node.args[0]):
                if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", s):
                    self.env_vars.add(s)

        if func_name == "open" and node.args:
            mode = "r"
            if len(node.args) > 1:
                m_vals = _extract_str_literals(node.args[1])
                if m_vals:
                    mode = m_vals[0]
            for kw in node.keywords:
                if kw.arg == "mode":
                    m_vals = _extract_str_literals(kw.value)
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
        found = []
        if isinstance(expr, ast.Name) and expr.id in self.var_paths:
            art = self._classify_artifact(self.var_paths[expr.id])
            if art:
                found.append(art)
        for s in _extract_str_literals(expr):
            art = self._classify_artifact(s)
            if art:
                found.append(art)
        return found

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if isinstance(node.value, ast.Attribute) and node.value.attr == "environ":
            for s in _extract_str_literals(node.slice):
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


class RootHTMLAnalyzer(HTMLParser):
    def __init__(self):
        super().__init__()
        self.internal_routes = set()
        self.external_links = set()
        self.controls = set()
        self.has_storage = False
        self.js_funcs = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_dict = dict(attrs)
        href = attr_dict.get("href", "")
        if href:
            if href.startswith(("http://", "https://")):
                self.external_links.add(href)
            elif not href.startswith(("#", "mailto:", "javascript:")):
                self.internal_routes.add(href)
        if tag in ("input", "select", "textarea", "button"):
            el_id = attr_dict.get("id")
            if el_id:
                self.controls.add(f"{tag}#{el_id}")


def parse_workflows() -> list[dict]:
    workflows = []
    if not WORKFLOWS_DIR.exists():
        return workflows
    for yml_path in sorted(WORKFLOWS_DIR.glob("*.y*ml")):
        text = yml_path.read_text(encoding="utf-8", errors="replace")
        rel = yml_path.relative_to(ROOT).as_posix()

        triggers = []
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

        workflows.append({
            "path": rel,
            "name": yml_path.name,
            "trigger": ", ".join(triggers) if triggers else "—",
            "executes": list(dict.fromkeys(py_targets)),
            "secrets": secrets,
            "shell_only": has_shell,
        })
    return workflows


def load_cached_summaries(map_path: Path) -> tuple[dict[str, tuple[str, str]], dict[str, tuple[int, str]]]:
    by_hash: dict[str, tuple[str, str]] = {}
    by_lines: dict[str, tuple[int, str]] = {}
    if not map_path.exists():
        return by_hash, by_lines

    heading_re = re.compile(r"^### `([^`]+)` \((\d+) lines\)\s*(?:<!--\s*sha256:([0-9a-fA-F]+)\s*-->)?\s*$")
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
                summary = p_match.group(1).strip()
                inline_hash = p_match.group(2) or current_hash
                if summary and summary != "—":
                    if inline_hash:
                        by_hash[current_rel] = (inline_hash.lower(), summary)
                    elif current_lines is not None:
                        by_lines[current_rel] = (current_lines, summary)
                current_rel = None
                current_lines = None
                current_hash = None

    return by_hash, by_lines


def summarize_with_openrouter(rel_path: str, analyzer: PyFileAnalyzer, source: str, api_key: str) -> str | None:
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

        payload = json.dumps({
            "model": model_id,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a terse systems architect documenting a Python automation engine. "
                        "Reply in at most 2 plain sentences (max 38 words total). "
                        "Sentence 1: exact job this script performs. "
                        "Sentence 2: upstream inputs required and downstream files/APIs mutated. "
                        "No markdown, no bullet points, no filler."
                    ),
                },
                {"role": "user", "content": digest},
            ],
            "temperature": 0.1,
            "max_tokens": 250,
        }).encode("utf-8")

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
                    if text:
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
    external_py = []
    for p in sorted(ROOT.rglob("*.py")):
        if any(part in IGNORED_DIRS for part in p.parts):
            continue
        if SCRIPTS_DIR not in p.parents:
            external_py.append(p)
    return script_files, external_py


def audit_html(html_info: RootHTMLAnalyzer) -> tuple[list[str], list[str]]:
    broken = []
    repo_prefix = f"/{ROOT.name}/"
    for route in sorted(html_info.internal_routes):
        norm = route
        if norm.startswith(repo_prefix):
            norm = norm[len(repo_prefix):]
        norm = norm.lstrip("./")
        if not norm:
            continue
        target = ROOT / norm
        if not target.exists() and not (target / "index.html").exists():
            broken.append(route)

    unlinked = []
    tools_dir = ROOT / "tools"
    if tools_dir.exists():
        linked_norm = {r.lstrip("./") for r in html_info.internal_routes}
        for sub in sorted(tools_dir.iterdir()):
            if sub.is_dir() and (sub / "index.html").exists():
                rel_route = f"tools/{sub.name}/"
                if rel_route not in linked_norm and f"/{rel_route}" not in linked_norm:
                    unlinked.append(f"/{rel_route}")
    return broken, unlinked


def main() -> None:
    now_aedt = datetime.datetime.now(AEDT).strftime("%Y-%m-%d %H:%M AEDT")
    workflows = parse_workflows()
    script_files, external_py = discover_python_files()
    all_py_files = script_files + external_py

    cached_by_hash, cached_by_lines = load_cached_summaries(OUTPUT_MAP)
    seen_hashes: dict[str, str] = {}
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    api_calls_made = 0
    max_api_calls_per_run = 15  # Protects 50 RPD / 20 RPM free ceiling

    py_records = []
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

        py_records.append({
            "rel": rel,
            "lines": line_count,
            "hash": content_hash,
            "analyzer": analyzer,
            "purpose": purpose,
            "summary_source": summary_source,
            "git": get_git_provenance(rel),
        })

    html_lines = 0
    html_info = RootHTMLAnalyzer()
    broken_links = []
    unlinked_tools = []
    if INDEX_HTML.exists():
        html_src = INDEX_HTML.read_text(encoding="utf-8", errors="replace")
        html_lines = len(html_src.splitlines())
        html_info.feed(html_src)
        html_info.has_storage = bool(re.search(r"localStorage|sessionStorage|URLSearchParams", html_src))
        html_info.js_funcs = set(re.findall(r"function\s+([a-zA-Z0-9_]+)\s*\(", html_src))
        broken_links, unlinked_tools = audit_html(html_info)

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

    known_py_rels = {r["rel"] for r in py_records}
    py_by_stem = {Path(r["rel"]).stem: r["rel"] for r in py_records}
    missing_wf_targets = []

    for wf in workflows:
        wf_label = f"{wf['name']}<br/>({wf['trigger']})"
        wf_nid = get_node(wf_label)
        for target in wf["executes"]:
            t_nid = get_node(target)
            mermaid_lines.append(f"    {wf_nid} --> {t_nid}")
            if target not in known_py_rels:
                missing_wf_targets.append((wf["path"], target))

    for rec in py_records:
        src_nid = get_node(rec["rel"])
        az: PyFileAnalyzer = rec["analyzer"]
        for imp in sorted(az.imports):
            base_imp = imp.split(".")[0]
            if base_imp in py_by_stem and py_by_stem[base_imp] != rec["rel"]:
                imp_nid = get_node(py_by_stem[base_imp])
                mermaid_lines.append(f"    {src_nid} -.->|imports| {imp_nid}")
        for inp in sorted(az.inputs):
            in_nid = get_node(inp, shape="stadium")
            mermaid_lines.append(f"    {in_nid} ==>|reads| {src_nid}")
        for out in sorted(az.outputs):
            out_nid = get_node(out, shape="stadium")
            mermaid_lines.append(f"    {src_nid} ==>|writes| {out_nid}")

    mermaid_lines.append("```")

    out = [
        "# REPO_MAP.md — Automated System, Flow & Provenance Architecture",
        (
            f"> Auto-generated on `{now_aedt}` | **{len(workflows)}** Workflows | "
            f"**{len(py_records)}** Python Scripts (`{total_py_lines:,}` lines) | "
            f"Root HTML: `{html_lines:,}` lines"
        ),
        "",
        "## 0. Map Authority & Blind-Spot Boundaries",
        "- **Verified (100% Deterministic):** Workflow cron/manual triggers, `python` CLI targets, direct module imports, literal/resolved `Path` & `open()` I/O, Git provenance (`fetch-depth: 0`), and root HTML broken-route checks.",
        "- **Inferred (Verify Before Major Refactors):** AI purpose summaries (`openrouter/free` / fallback `:free`) and helper-wrapped file writes.",
        "- **Static Blind Spots:** Shell-only workflow steps (`curl`, `git`, inline `python - <<`), dynamically interpolated slug folders (`tools/<slug>/`), and live API token/rate-limit health.",
        "",
        "## 1. Health & Broken-Reference Audit",
    ]

    for wf_path, missing_t in missing_wf_targets:
        out.append(f"- [!] **Missing Workflow Script Target:** `{wf_path}` executes `{missing_t}` (not found in repo)")
    for ext_p in external_py:
        out.append(f"- [!] **Non-`scripts/` Python File:** `{ext_p.relative_to(ROOT).as_posix()}` sits outside `scripts/` (included in scan below)")
    for bl in broken_links:
        out.append(f"- [!] **Broken Root HTML Link:** `index.html` links to `{bl}` (target not found)")
    if unlinked_tools:
        preview = ", ".join(f"`{u}`" for u in unlinked_tools[:10])
        more = f" (+{len(unlinked_tools) - 10} more)" if len(unlinked_tools) > 10 else ""
        out.append(f"- **Pages Not Linked in Root `index.html` ({len(unlinked_tools)}):** {preview}{more}")
    if not (missing_wf_targets or external_py or broken_links or unlinked_tools):
        out.append("- All workflow targets, Python paths, and root HTML routes verified clean.")

    out.extend([
        "",
        "## 2. End-to-End Execution & Data Flow",
        *mermaid_lines,
        "",
        "## 3. GitHub Actions Workflows (`.github/workflows/`)",
        "| Workflow | Trigger | Executes | Secrets Used |",
        "| :--- | :--- | :--- | :--- |",
    ])

    for wf in workflows:
        exec_str = ", ".join(f"`{e}`" for e in wf["executes"]) if wf["executes"] else ("*(shell/inline)*" if wf["shell_only"] else "—")
        sec_str = ", ".join(f"`{s}`" for s in wf["secrets"]) if wf["secrets"] else "—"
        out.append(f"| `{wf['path']}` | {wf['trigger']} | {exec_str} | {sec_str} |")

    out.extend([
        "",
        "## 4. File Provenance & Evolution Matrix (`git log`)",
        "| File | Originated | Last Modified (AEDT) | Commits | Latest Commit Note |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ])

    provenance_targets = (
        [(wf["path"], get_git_provenance(wf["path"])) for wf in workflows]
        + [(r["rel"], r["git"]) for r in py_records]
        + ([("index.html", get_git_provenance("index.html"))] if INDEX_HTML.exists() else [])
    )
    for fpath, g in provenance_targets:
        out.append(f"| `{fpath}` | {g['origin']} | {g['modified']} | {g['commits']} | {g['note']} |")

    out.extend([
        "",
        "## 5. Python Engines & Modules (Full Repo Scan)",
    ])

    for rec in py_records:
        az: PyFileAnalyzer = rec["analyzer"]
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

    if INDEX_HTML.exists():
        out.extend([
            "## 6. Root HTML Hub (`index.html`)",
            f"- **Size:** {html_lines} lines | **Client Storage/Query:** {'Yes' if html_info.has_storage else 'No'}",
            f"- **Internal Routes ({len(html_info.internal_routes)}):** {', '.join(f'`{r}`' for r in sorted(html_info.internal_routes)) or '—'}",
            f"- **External Destinations ({len(html_info.external_links)}):** {', '.join(f'`{r}`' for r in sorted(html_info.external_links)) or '—'}",
            f"- **Interactive Inputs/Controls:** {', '.join(f'`{c}`' for c in sorted(html_info.controls)) or '—'}",
            f"- **JS Functions / Fetch Calls:** `{', '.join(sorted(html_info.js_funcs)) or '—'}`",
            "",
        ])

    OUTPUT_MAP.write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
    print(f"[REPO_MAP] Generated {OUTPUT_MAP.name} | AI calls made: {api_calls_made}")


if __name__ == "__main__":
    main()
