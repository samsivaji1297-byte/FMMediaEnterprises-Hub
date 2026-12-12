#!/usr/bin/env python3
"""
Zero-Dependency Repository Process, Dependency, Git Provenance & Health Mapper (v2).
Scans .github/workflows/*.yml, scripts/**/*.py, requirements.txt, and root HTML
to generate a concise, token-efficient REPO_MAP.md at the repository root.
"""

import ast
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path

# Automatically resolve repo root when placed inside scripts/<subfolder>/
REPO_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_FILE = REPO_ROOT / "REPO_MAP.md"
SCRIPTS_DIR = REPO_ROOT / "scripts"
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"

# Australian Eastern Daylight Time (UTC+11)
AEDT = timezone(timedelta(hours=11))
IGNORE_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".github"}


# ---------------------------------------------------------------------------
# 0. GIT PROVENANCE HELPER (Replaces manual chat archaeology)
# ---------------------------------------------------------------------------
def get_git_provenance(rel_path: str) -> dict:
    """Extracts created date, last modified date, commit count, and latest commit note."""
    try:
        # Total commits touching this path
        count_res = subprocess.run(
            ["git", "rev-list", "--count", "HEAD", "--", rel_path],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=5
        )
        commits = int(count_res.stdout.strip()) if count_res.returncode == 0 and count_res.stdout.strip() else 0

        # Latest commit timestamp + subject
        last_res = subprocess.run(
            ["git", "log", "-1", "--format=%ct|%s", "--", rel_path],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=5
        )
        last_str, last_msg = "—", "—"
        if last_res.returncode == 0 and "|" in last_res.stdout:
            ts_str, msg = last_res.stdout.strip().split("|", 1)
            dt = datetime.fromtimestamp(int(ts_str), tz=AEDT)
            last_str = dt.strftime("%Y-%m-%d %H:%M")
            last_msg = msg[:55] + ("…" if len(msg) > 55 else "")

        # Origin (first added) timestamp
        first_res = subprocess.run(
            ["git", "log", "--diff-filter=A", "--follow", "--format=%ct", "--", rel_path],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=5
        )
        origin_str = "—"
        if first_res.returncode == 0 and first_res.stdout.strip():
            first_ts = int(first_res.stdout.strip().splitlines()[-1])
            origin_str = datetime.fromtimestamp(first_ts, tz=AEDT).strftime("%Y-%m-%d")

        return {
            "origin": origin_str,
            "last_mod": last_str,
            "commits": commits,
            "last_msg": last_msg,
        }
    except Exception:
        return {"origin": "—", "last_mod": "—", "commits": 0, "last_msg": "—"}


# ---------------------------------------------------------------------------
# 1. WORKFLOW (.YML) PARSER
# ---------------------------------------------------------------------------
def parse_workflows() -> list[dict]:
    workflows = []
    if not WORKFLOWS_DIR.exists():
        return workflows

    for yml_path in sorted(WORKFLOWS_DIR.glob("*.y*ml")):
        text = yml_path.read_text(encoding="utf-8", errors="ignore")
        rel_path = yml_path.relative_to(REPO_ROOT).as_posix()

        name_match = re.search(r"^name:\s*(.+)$", text, re.MULTILINE)
        wf_name = name_match.group(1).strip().strip("'\"") if name_match else yml_path.stem

        crons = re.findall(r"cron:\s*['\"]([^'\"]+)['\"]", text)
        triggers = []
        if crons:
            triggers.append(f"cron({', '.join(crons)})")
        if re.search(r"^\s*workflow_dispatch:", text, re.MULTILINE):
            triggers.append("manual")
        if re.search(r"^\s*push:", text, re.MULTILINE):
            triggers.append("push")

        # Deduplicate executed python scripts while preserving order
        raw_calls = re.findall(r"python3?\s+(?:-[a-zA-Z]\s+)?([^\s;&|\"']+\.py)", text)
        py_calls = list(dict.fromkeys(raw_calls))
        secrets = sorted(set(re.findall(r"secrets\.([A-Z0-9_]+)", text)))

        workflows.append({
            "file": rel_path,
            "name": wf_name,
            "triggers": ", ".join(triggers) if triggers else "other",
            "scripts": py_calls,
            "secrets": secrets,
            "git": get_git_provenance(rel_path),
        })
    return workflows


# ---------------------------------------------------------------------------
# 2. PYTHON AST ANALYZER (With Variable/Path Resolution)
# ---------------------------------------------------------------------------
def _extract_str_template(node: ast.AST, var_paths: dict[str, str] | None = None) -> str | None:
    """Reconstructs static strings, Path variables, or f-string path templates."""
    if isinstance(node, ast.Name) and var_paths and node.id in var_paths:
        return var_paths[node.id]
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for val in node.values:
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                parts.append(val.value)
            elif isinstance(val, ast.FormattedValue):
                parts.append("{var}")
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        left = _extract_str_template(node.left, var_paths)
        right = _extract_str_template(node.right, var_paths)
        if left and right:
            return f"{left.rstrip('/')}/{right.lstrip('/')}"
    if isinstance(node, ast.Call):
        # Handle Path("foo/bar")
        if isinstance(node.func, ast.Name) and node.func.id == "Path" and node.args:
            return _extract_str_template(node.args[0], var_paths)
    return None


class PyFileAnalyzer(ast.NodeVisitor):
    def __init__(self, rel_path: str):
        self.rel_path = rel_path
        self.imports: set[str] = set()
        self.functions: list[str] = []
        self.classes: list[str] = []
        self.env_vars: set[str] = set()
        self.file_reads: set[str] = set()
        self.file_writes: set[str] = set()
        self.subprocess_calls: set[str] = set()
        self.external_apis: set[str] = set()
        self.string_paths: list[tuple[int, str]] = []
        self.var_paths: dict[str, str] = {}

    def visit_Assign(self, node: ast.Assign):
        # Track constants like REGISTRY_FILE = Path("data/tools_registry.json")
        val_str = _extract_str_template(node.value, self.var_paths)
        if val_str and ("/" in val_str or "." in val_str):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.var_paths[target.id] = val_str
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            self.imports.add(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module:
            self.imports.add(node.module)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef):
        self.classes.append(node.name)
        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef):
        args = [a.arg for a in node.args.args if a.arg != "self"]
        self.functions.append(f"{node.name}({', '.join(args[:4])})")
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef):
        args = [a.arg for a in node.args.args if a.arg != "self"]
        self.functions.append(f"async {node.name}({', '.join(args[:4])})")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        func_name = self._get_call_name(node.func)

        # Environment variables
        if func_name in {"os.getenv", "os.environ.get"} and node.args:
            val = _extract_str_template(node.args[0], self.var_paths)
            if val:
                self.env_vars.add(val)

        # open() reads & writes (resolving Path variables too)
        if func_name == "open" and node.args:
            target = _extract_str_template(node.args[0], self.var_paths)
            mode = "r"
            if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                mode = str(node.args[1].value)
            for kw in node.keywords:
                if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                    mode = str(kw.value.value)
            if target:
                clean_target = self._normalize_repo_rel(target)
                if any(m in mode for m in ("w", "a", "x")):
                    self.file_writes.add(clean_target)
                else:
                    self.file_reads.add(clean_target)

        # Path(...).write_text / write_bytes / read_text / read_bytes
        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if attr in {"write_text", "write_bytes"}:
                target = _extract_str_template(node.func.value, self.var_paths)
                if target:
                    self.file_writes.add(self._normalize_repo_rel(target))
            elif attr in {"read_text", "read_bytes"}:
                target = _extract_str_template(node.func.value, self.var_paths)
                if target:
                    self.file_reads.add(self._normalize_repo_rel(target))

        # Subprocess calls
        if func_name in {"subprocess.run", "subprocess.Popen", "subprocess.call", "os.system"}:
            for arg in node.args:
                if isinstance(arg, (ast.List, ast.Tuple)):
                    for elt in arg.elts:
                        val = _extract_str_template(elt, self.var_paths)
                        if val and val.endswith(".py"):
                            self.subprocess_calls.add(val)
                else:
                    val = _extract_str_template(arg, self.var_paths)
                    if val and ".py" in val:
                        self.subprocess_calls.add(val)

        # External API domains
        for arg in node.args:
            val = _extract_str_template(arg, self.var_paths)
            if val and val.startswith(("http://", "https://")):
                domain_match = re.match(r"https?://([^/]+)", val)
                if domain_match:
                    self.external_apis.add(domain_match.group(1))

        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript):
        name = self._get_call_name(node.value)
        if name == "os.environ" and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
            self.env_vars.add(node.slice.value)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant):
        if isinstance(node.value, str):
            val = node.value.strip()
            # Skip URLs, MIME types, format strings, and wildcard globs (* or ?)
            if (
                "/" in val
                and not val.startswith(("http://", "https://", "//", "/", "application/", "text/", "image/", "video/"))
                and re.search(r"\.(py|json|csv|html|xml|md|txt|mp4|png|jpg|yml|yaml)$", val)
                and "{" not in val
                and "*" not in val
                and "?" not in val
            ):
                self.string_paths.append((node.lineno, val))

    def _normalize_repo_rel(self, path_str: str) -> str:
        # Strip leading REPO_ROOT/ or root/ placeholders if reconstructed from Path expressions
        return re.sub(r"^(?:REPO_ROOT|PROJECT_ROOT|ROOT|BASE_DIR)/", "", path_str).lstrip("./")

    def _get_call_name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            base = self._get_call_name(node.value)
            return f"{base}.{node.attr}" if base else node.attr
        return ""


def parse_python_files() -> dict[str, dict]:
    py_files = {}
    if not SCRIPTS_DIR.exists():
        return py_files

    for py_path in sorted(SCRIPTS_DIR.rglob("*.py")):
        if any(part in IGNORE_DIRS for part in py_path.parts):
            continue
        rel_path = py_path.relative_to(REPO_ROOT).as_posix()
        source = py_path.read_text(encoding="utf-8", errors="ignore")
        line_count = len(source.splitlines())

        try:
            tree = ast.parse(source, filename=rel_path)
            docstring = ast.get_docstring(tree) or ""
            first_doc_line = docstring.strip().splitlines()[0] if docstring.strip() else "—"
            analyzer = PyFileAnalyzer(rel_path)
            analyzer.visit(tree)

            py_files[rel_path] = {
                "lines": line_count,
                "summary": first_doc_line,
                "imports": sorted(analyzer.imports),
                "classes": analyzer.classes,
                "functions": analyzer.functions,
                "env_vars": sorted(analyzer.env_vars),
                "reads": sorted(analyzer.file_reads),
                "writes": sorted(analyzer.file_writes),
                "subprocesses": sorted(analyzer.subprocess_calls),
                "apis": sorted(analyzer.external_apis),
                "string_paths": analyzer.string_paths,
                "git": get_git_provenance(rel_path),
            }
        except SyntaxError as e:
            py_files[rel_path] = {
                "lines": line_count,
                "summary": f"SYNTAX ERROR line {e.lineno}: {e.msg}",
                "imports": [], "classes": [], "functions": [],
                "env_vars": [], "reads": [], "writes": [],
                "subprocesses": [], "apis": [], "string_paths": [],
                "git": get_git_provenance(rel_path),
            }
    return py_files


# ---------------------------------------------------------------------------
# 3. ROOT HTML & CLIENT JS PARSER
# ---------------------------------------------------------------------------
class RootHTMLAnalyzer(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []
        self.assets: list[str] = []
        self.inputs: list[str] = []
        self.in_script = False
        self.script_blocks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attr_dict = dict(attrs)
        if tag == "a" and attr_dict.get("href"):
            self.links.append(attr_dict["href"])
        elif tag == "link" and attr_dict.get("href"):
            self.assets.append(attr_dict["href"])
        elif tag == "script":
            if attr_dict.get("src"):
                self.assets.append(attr_dict["src"])
            else:
                self.in_script = True
        elif tag in {"input", "select", "textarea", "button"}:
            ident = attr_dict.get("id") or attr_dict.get("name") or attr_dict.get("onclick") or tag
            self.inputs.append(f"{tag}#{ident}")

    def handle_endtag(self, tag: str):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data: str):
        if self.in_script:
            self.script_blocks.append(data)


def parse_root_html() -> dict:
    index_path = REPO_ROOT / "index.html"
    if not index_path.exists():
        return {}

    raw = index_path.read_text(encoding="utf-8", errors="ignore")
    parser = RootHTMLAnalyzer()
    parser.feed(raw)

    internal_routes = []
    external_links = []
    for href in parser.links:
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("javascript:"):
            continue
        if href.startswith(("http://", "https://")):
            if "samsivaji1297-byte.github.io/FMMediaEnterprises-Hub" in href:
                route = href.split("FMMediaEnterprises-Hub", 1)[1] or "/"
                internal_routes.append(route)
            else:
                external_links.append(href)
        else:
            internal_routes.append(href)

    js_code = "\n".join(parser.script_blocks)
    js_funcs = sorted(set(re.findall(r"function\s+([a-zA-Z0-9_]+)\s*\(", js_code)))
    js_fetches = sorted(set(re.findall(r"fetch\(\s*['\"]([^'\"]+)['\"]", js_code)))
    uses_storage = bool(re.search(r"(localStorage|sessionStorage|URLSearchParams)", js_code))

    return {
        "lines": len(raw.splitlines()),
        "internal_routes": sorted(set(internal_routes)),
        "external_links": sorted(set(external_links)),
        "assets": sorted(set(parser.assets)),
        "inputs": sorted(set(parser.inputs)),
        "js_funcs": js_funcs,
        "js_fetches": js_fetches,
        "uses_storage": uses_storage,
        "git": get_git_provenance("index.html"),
    }


# ---------------------------------------------------------------------------
# 4. HEALTH, WIRING & BROKEN-PATH AUDITOR
# ---------------------------------------------------------------------------
def audit_repo(workflows: list[dict], py_files: dict[str, dict], html_info: dict) -> dict:
    issues = []
    triggered_scripts = set()

    for wf in workflows:
        for script_ref in wf["scripts"]:
            triggered_scripts.add(script_ref)
            if not (REPO_ROOT / script_ref).exists():
                issues.append(f"**Broken Workflow Target:** `{wf['file']}` calls `{script_ref}` (file not found)")

    stem_to_paths = defaultdict(list)
    for rel_path in py_files:
        stem_to_paths[Path(rel_path).stem].append(rel_path)

    imported_scripts = set()
    for rel_path, info in py_files.items():
        for imp in info["imports"]:
            leaf = imp.split(".")[-1]
            if leaf in stem_to_paths:
                for target in stem_to_paths[leaf]:
                    if target != rel_path:
                        imported_scripts.add(target)

        for sub in info["subprocesses"]:
            if not (REPO_ROOT / sub).exists():
                issues.append(f"**Broken Subprocess Path:** `{rel_path}` invokes `{sub}` (file not found)")
            else:
                imported_scripts.add(sub)

        for lineno, spath in info["string_paths"]:
            if spath in info["writes"]:
                continue
            if not (REPO_ROOT / spath).exists():
                issues.append(f"**Missing Referenced Path:** `{rel_path}:{lineno}` references `{spath}`")

    linked_routes = set()
    if html_info:
        for route in html_info["internal_routes"]:
            clean_route = route.split("?")[0].split("#")[0].lstrip("/")
            if not clean_route:
                continue
            linked_routes.add(clean_route.rstrip("/"))
            candidate_file = REPO_ROOT / clean_route
            candidate_dir_index = REPO_ROOT / clean_route / "index.html"
            if not candidate_file.exists() and not candidate_dir_index.exists():
                issues.append(f"**Broken Root HTML Link:** `index.html` links to `{route}` (target not found)")

    orphans = [
        rel_path for rel_path in sorted(py_files)
        if not rel_path.endswith("__init__.py")
        and rel_path not in triggered_scripts
        and rel_path not in imported_scripts
    ]

    unlinked_pages = []
    for folder in ("tools", "wiki"):
        folder_path = REPO_ROOT / folder
        if folder_path.exists():
            for child in sorted(folder_path.iterdir()):
                if child.is_dir() and (child / "index.html").exists():
                    route_key = f"{folder}/{child.name}"
                    if route_key not in linked_routes:
                        unlinked_pages.append(f"/{route_key}/")

    return {
        "issues": issues,
        "orphans": orphans,
        "unlinked_pages": unlinked_pages,
        "stem_to_paths": stem_to_paths,
    }


# ---------------------------------------------------------------------------
# 5. MARKDOWN GENERATOR
# ---------------------------------------------------------------------------
def build_markdown(workflows: list[dict], py_files: dict[str, dict], html_info: dict, audit: dict) -> str:
    now_str = datetime.now(AEDT).strftime("%Y-%m-%d %H:%M AEDT")
    total_py_lines = sum(v["lines"] for v in py_files.values())

    lines = [
        "# REPO_MAP.md — Automated System, Flow & Provenance Architecture",
        f"> Auto-generated on `{now_str}` | **{len(workflows)}** Workflows | **{len(py_files)}** Python Scripts (`{total_py_lines:,}` lines) | Root HTML: `{html_info.get('lines', 0):,}` lines",
        "",
        "## 1. Health & Broken-Reference Audit",
    ]

    if audit["issues"]:
        for issue in audit["issues"]:
            lines.append(f"- [!] {issue}")
    else:
        lines.append("- [OK] Zero broken workflow targets, subprocess paths, or root HTML routes detected.")

    if audit["orphans"]:
        lines.append(f"- **Unwired / Orphaned Scripts ({len(audit['orphans'])}):** " + ", ".join(f"`{o}`" for o in audit["orphans"]))
    if audit["unlinked_pages"]:
        sample = ", ".join(f"`{p}`" for p in audit["unlinked_pages"][:10])
        extra = f" (+{len(audit['unlinked_pages']) - 10} more)" if len(audit["unlinked_pages"]) > 10 else ""
        lines.append(f"- **Pages Not Linked in Root `index.html` ({len(audit['unlinked_pages'])}):** {sample}{extra}")

    # Section 2: Mermaid Process Flow
    lines.extend([
        "",
        "## 2. End-to-End Execution & Data Flow",
        "```mermaid",
        "flowchart LR",
    ])

    node_ids = {}
    def get_id(label: str) -> str:
        if label not in node_ids:
            node_ids[label] = f"N{len(node_ids)}"
        return node_ids[label]

    for wf in workflows:
        wf_id = get_id(wf["file"])
        lines.append(f'    {wf_id}["{Path(wf["file"]).name}<br/>({wf["triggers"]})"]')
        for sc in wf["scripts"]:
            sc_id = get_id(sc)
            lines.append(f'    {sc_id}["{sc}"]')
            lines.append(f"    {wf_id} --> {sc_id}")

    for rel_path, info in py_files.items():
        src_id = get_id(rel_path)
        lines.append(f'    {src_id}["{rel_path}"]')
        for imp in info["imports"]:
            leaf = imp.split(".")[-1]
            for target in audit["stem_to_paths"].get(leaf, []):
                if target != rel_path:
                    tgt_id = get_id(target)
                    lines.append(f"    {src_id} -.->|imports| {tgt_id}")
        for w in info["writes"]:
            art_id = get_id(f"ART:{w}")
            lines.append(f'    {art_id}(["{w}"])')
            lines.append(f"    {src_id} ==>|writes| {art_id}")
        for r in info["reads"]:
            art_id = get_id(f"ART:{r}")
            lines.append(f'    {art_id}(["{r}"])')
            lines.append(f"    {art_id} ==>|reads| {src_id}")

    lines.append("```")

    # Section 3: Workflows Table
    lines.extend([
        "",
        "## 3. GitHub Actions Workflows (`.github/workflows/`)",
        "| Workflow | Trigger | Executes | Secrets Used |",
        "| :--- | :--- | :--- | :--- |",
    ])
    for wf in workflows:
        exec_str = ", ".join(f"`{s}`" for s in wf["scripts"]) or "—"
        sec_str = ", ".join(f"`{s}`" for s in wf["secrets"]) or "—"
        lines.append(f"| `{wf['file']}` | {wf['triggers']} | {exec_str} | {sec_str} |")

    # Section 4: Git Provenance & Lineage Matrix (Replaces manual chat tracking)
    lines.extend([
        "",
        "## 4. File Provenance & Evolution Matrix (`git log`)",
        "| File | Originated | Last Modified (AEDT) | Commits | Latest Commit Note |",
        "| :--- | :---: | :---: | :---: | :--- |",
    ])
    for wf in workflows:
        g = wf["git"]
        lines.append(f"| `{wf['file']}` | {g['origin']} | {g['last_mod']} | {g['commits']} | {g['last_msg']} |")
    for rel_path, info in py_files.items():
        g = info["git"]
        lines.append(f"| `{rel_path}` | {g['origin']} | {g['last_mod']} | {g['commits']} | {g['last_msg']} |")
    if html_info:
        g = html_info["git"]
        lines.append(f"| `index.html` | {g['origin']} | {g['last_mod']} | {g['commits']} | {g['last_msg']} |")

    # Section 5: Python Modules Inventory
    lines.extend([
        "",
        "## 5. Python Engines & Modules (`scripts/`)",
    ])
    for rel_path, info in py_files.items():
        lines.append(f"### `{rel_path}` ({info['lines']} lines)")
        lines.append(f"- **Purpose:** {info['summary']}")
        if info["imports"]:
            lines.append(f"- **Imports:** `{', '.join(info['imports'])}`")
        if info["reads"]:
            lines.append(f"- **Inputs (Reads):** {', '.join(f'`{r}`' for r in info['reads'])}")
        if info["writes"]:
            lines.append(f"- **Outputs (Writes):** {', '.join(f'`{w}`' for w in info['writes'])}")
        if info["apis"]:
            lines.append(f"- **External APIs:** {', '.join(f'`{a}`' for a in info['apis'])}")
        if info["env_vars"]:
            lines.append(f"- **Env / Secrets:** {', '.join(f'`{e}`' for e in info['env_vars'])}")
        if info["classes"] or info["functions"]:
            sigs = [f"class {c}" for c in info["classes"]] + info["functions"]
            lines.append(f"- **Signatures:** `{', '.join(sigs[:12])}`" + (" ..." if len(sigs) > 12 else ""))
        lines.append("")

    # Section 6: Root HTML Hub Wiring
    if html_info:
        lines.extend([
            "## 6. Root HTML Hub (`index.html`)",
            f"- **Size:** {html_info['lines']} lines | **Client Storage/Query:** {'Yes' if html_info['uses_storage'] else 'No'}",
            f"- **Internal Routes ({len(html_info['internal_routes'])}):** " + (", ".join(f"`{r}`" for r in html_info["internal_routes"][:20]) or "None"),
            f"- **External Destinations ({len(html_info['external_links'])}):** " + (", ".join(f"`{e}`" for e in html_info["external_links"][:15]) or "None"),
            f"- **Interactive Inputs/Controls:** " + (", ".join(f"`{i}`" for i in html_info["inputs"][:15]) or "None"),
            f"- **JS Functions / Fetch Calls:** `{', '.join(html_info['js_funcs'] + html_info['js_fetches']) or 'None'}`",
        ])

    return "\n".join(lines).strip() + "\n"


def main():
    workflows = parse_workflows()
    py_files = parse_python_files()
    html_info = parse_root_html()
    audit = audit_repo(workflows, py_files, html_info)
    markdown = build_markdown(workflows, py_files, html_info, audit)
    OUTPUT_FILE.write_text(markdown, encoding="utf-8")
    print(f"Generated {OUTPUT_FILE.relative_to(REPO_ROOT)} ({len(markdown.splitlines())} lines)")


if __name__ == "__main__":
    main()
