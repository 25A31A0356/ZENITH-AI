"""ZENITH Developer Studio API: workspace/GitHub code inspection, static review, test & doc generation."""
import ast
import base64
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.prompts import CHAT_SYSTEM_PROMPT
from backend.app.ai.provider import llm_gateway
from backend.app.api.auth import get_current_user
from backend.app.config import WORKSPACE_SANDBOX_DIR, settings
from backend.app.core.security import contains_secret_like_content, deobfuscate_secret, resolve_safe_path
from backend.app.db.models import ExecutionLog, ToolConnection, User, gen_id
from backend.app.db.session import get_db

router = APIRouter(prefix="/api/dev", tags=["Developer Studio"])


class SandboxWriteRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., max_length=200000)
    approved: bool = False


class CodeAnalyzeRequest(BaseModel):
    source: str = Field(default="sandbox", pattern="^(sandbox|github|snippet)$")
    path: Optional[str] = None
    repo: Optional[str] = None
    branch: str = "main"
    code: Optional[str] = None


class GitHubInspectRequest(BaseModel):
    repo: str = Field(..., min_length=3, max_length=160)
    action: str = Field(default="get_tree", pattern="^(get_repo|get_tree|get_file|list_issues|list_pulls|list_commits)$")
    path: Optional[str] = None
    branch: str = "main"


def _static_code_audit(filename: str, code: str) -> Dict[str, Any]:
    findings: List[Dict[str, str]] = []
    symbols: List[str] = []
    dependencies: List[Dict[str, str]] = []
    ext = Path(filename).suffix.lower()

    if contains_secret_like_content(code):
        findings.append({"severity": "high", "message": "Potential hardcoded secret/token pattern detected."})

    if ext == ".py":
        try:
            tree = ast.parse(code)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(f"def {node.name}()")
                    if not ast.get_docstring(node):
                        findings.append({"severity": "low", "message": f"Function '{node.name}' lacks a docstring (line {node.lineno})."})
                elif isinstance(node, ast.ClassDef):
                    symbols.append(f"class {node.name}")
                elif isinstance(node, ast.ExceptHandler) and node.type is None:
                    findings.append({"severity": "medium", "message": f"Bare `except:` clause detected (line {node.lineno})."})
                elif isinstance(node, ast.Call):
                    fn_name = getattr(node.func, "id", "") or getattr(node.func, "attr", "")
                    if fn_name in ("eval", "exec"):
                        findings.append({"severity": "high", "message": f"Dynamic `{fn_name}()` call detected (line {node.lineno})."})
                    for kw in node.keywords:
                        if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                            findings.append({"severity": "high", "message": f"Subprocess call with `shell=True` (line {node.lineno})."})
        except SyntaxError as exc:
            findings.append({"severity": "critical", "message": f"Python SyntaxError on line {exc.lineno}: {exc.msg}"})

    if filename.endswith("requirements.txt"):
        for line in code.splitlines():
            clean = line.strip()
            if clean and not clean.startswith("#"):
                pinned = "==" in clean or ">=" in clean
                dependencies.append({"package": clean, "pinned": str(pinned)})
                if not pinned:
                    findings.append({"severity": "low", "message": f"Dependency '{clean}' is unpinned."})

    if filename.endswith("package.json"):
        try:
            pkg = json.loads(code)
            for section in ("dependencies", "devDependencies"):
                for name, ver in (pkg.get(section) or {}).items():
                    dependencies.append({"package": f"{name}@{ver}", "section": section})
        except Exception:
            findings.append({"severity": "medium", "message": "Malformed JSON in package.json."})

    if not ext == ".py" and not dependencies and ("eval(" in code or "innerHTML" in code):
        findings.append({"severity": "medium", "message": "Check unsafe DOM `innerHTML` or `eval()` usage."})

    lines_count = len(code.splitlines())
    test_stub = _build_test_stub(filename, symbols)
    docs_md = (
        f"# Code Documentation: `{filename}`\n\n"
        f"- **Lines:** {lines_count}\n"
        f"- **Detected Symbols:** {', '.join(symbols) or 'none'}\n"
        f"- **Audit Findings:** {len(findings)}\n"
    )
    return {
        "filename": filename,
        "lines": lines_count,
        "symbols": symbols,
        "dependencies": dependencies,
        "findings": findings,
        "generated_tests": test_stub,
        "generated_docs": docs_md,
    }


def _build_test_stub(filename: str, symbols: List[str]) -> str:
    stem = Path(filename).stem
    fn_names = [s.replace("def ", "").replace("()", "") for s in symbols if s.startswith("def ") and not s.startswith("def _")]
    if filename.endswith(".py"):
        tests = "\n\n".join(
            f"def test_{fn}_basic():\n    # TODO: replace with concrete assertions for {fn}\n    assert callable({fn})"
            for fn in (fn_names[:4] or ["module_loads"])
        )
        return f'"""Auto-generated pytest starter for {filename}."""\n\n\n{tests}\n'
    return f"// Starter unit test outline for {filename} ({stem})\n// Symbols detected: {', '.join(symbols) or 'none'}\n"


async def _resolve_github_token(db: AsyncSession) -> str:
    if settings.github_token.strip():
        return settings.github_token.strip()
    c_res = await db.execute(select(ToolConnection).where(ToolConnection.tool_id == "github_api"))
    conn = c_res.scalar_one_or_none()
    if conn and conn.config_meta:
        raw = str(conn.config_meta.get("token") or "")
        return deobfuscate_secret(raw) if raw.startswith("fernet:") else raw
    return ""


@router.get("/sandbox/files")
async def list_sandbox_files(
    path: Optional[str] = None,
    current_user: User = Depends(get_current_user),
):
    if path:
        try:
            safe = resolve_safe_path(path, WORKSPACE_SANDBOX_DIR)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        if not safe.exists() or not safe.is_file():
            raise HTTPException(status_code=404, detail="Sandbox file not found")
        return {"path": path, "content": safe.read_text(encoding="utf-8", errors="replace")[:100000]}

    files = [
        p.relative_to(WORKSPACE_SANDBOX_DIR).as_posix()
        for p in sorted(WORKSPACE_SANDBOX_DIR.rglob("*"))
        if p.is_file() and p.name != ".gitkeep"
    ]
    return {"files": files[:150]}


@router.post("/sandbox/write")
async def write_sandbox_file(
    req: SandboxWriteRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not req.approved:
        raise HTTPException(status_code=403, detail="Explicit confirmation (`approved=true`) is required before writing workspace files.")
    try:
        safe = resolve_safe_path(req.path, WORKSPACE_SANDBOX_DIR)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    safe.parent.mkdir(parents=True, exist_ok=True)
    safe.write_text(req.content, encoding="utf-8")
    db.add(
        ExecutionLog(
            id=gen_id("log"),
            user_id=current_user.id,
            stage="DEVELOPER_STUDIO",
            agent_name="CodingAgent",
            tool_id="workspace_file_write",
            permission_level="WRITE",
            status="INFO",
            message=f"Saved sandbox file '{req.path}' ({len(req.content)} chars).",
        )
    )
    await db.commit()
    return {"ok": True, "path": req.path, "bytes": len(req.content.encode("utf-8"))}


@router.post("/analyze")
async def analyze_code(
    req: CodeAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    filename = req.path or "snippet.py"
    code = req.code or ""

    if req.source == "sandbox":
        if not req.path:
            raise HTTPException(status_code=400, detail="path is required for sandbox analysis")
        try:
            safe = resolve_safe_path(req.path, WORKSPACE_SANDBOX_DIR)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc))
        if not safe.exists():
            raise HTTPException(status_code=404, detail="Sandbox file not found")
        code = safe.read_text(encoding="utf-8", errors="replace")
    elif req.source == "github":
        if not req.repo or not req.path:
            raise HTTPException(status_code=400, detail="repo and path are required for GitHub file analysis")
        gh = await inspect_github_repo(
            GitHubInspectRequest(repo=req.repo, action="get_file", path=req.path, branch=req.branch),
            current_user=current_user,
            db=db,
        )
        code = gh.get("decoded_content", "")

    audit = _static_code_audit(filename, code)
    llm_cfg = await llm_gateway.resolve_config(db)
    review_note = ""
    if llm_cfg.get("provider") not in ("local", None) and (llm_cfg.get("api_key") or llm_cfg.get("provider") == "ollama"):
        res = await llm_gateway.complete(
            system_prompt=CHAT_SYSTEM_PROMPT,
            user_prompt=(
                f"Review `{filename}` concisely. Highlight bugs, edge cases, and modularity improvements.\n\n```\n{code[:6000]}\n```"
            ),
            config=llm_cfg,
            fallback_fn=lambda: "",
        )
        if res.get("live_api"):
            review_note = res["text"]

    audit["ai_review"] = review_note or (
        f"Static inspection completed ({len(audit['findings'])} finding(s), {len(audit['symbols'])} symbol(s)). "
        "Configure Gemini/OpenAI/Groq/Ollama in Settings for deeper semantic code review."
    )
    return audit


@router.post("/github/inspect")
async def inspect_github_repo(
    req: GitHubInspectRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if "/" not in req.repo:
        raise HTTPException(status_code=400, detail="Repository must be in 'owner/repo' format.")
    token = await _resolve_github_token(db)
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "ZENITH-AI-DevStudio",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    base = "https://api.github.com"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if req.action == "get_repo":
                resp = await client.get(f"{base}/repos/{req.repo}", headers=headers)
            elif req.action == "get_tree":
                resp = await client.get(
                    f"{base}/repos/{req.repo}/git/trees/{req.branch}",
                    headers=headers,
                    params={"recursive": "1"},
                )
            elif req.action == "get_file":
                fpath = (req.path or "README.md").lstrip("/")
                resp = await client.get(
                    f"{base}/repos/{req.repo}/contents/{fpath}",
                    headers=headers,
                    params={"ref": req.branch},
                )
            elif req.action == "list_pulls":
                resp = await client.get(f"{base}/repos/{req.repo}/pulls", headers=headers, params={"per_page": 15})
            elif req.action == "list_commits":
                resp = await client.get(f"{base}/repos/{req.repo}/commits", headers=headers, params={"per_page": 15})
            else:
                resp = await client.get(f"{base}/repos/{req.repo}/issues", headers=headers, params={"per_page": 15})
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GitHub API request failed: {exc}")

    if resp.status_code == 401 or resp.status_code == 403 or resp.status_code == 404:
        msg = "GitHub request failed"
        try:
            msg = resp.json().get("message", msg)
        except Exception:
            pass
        raise HTTPException(
            status_code=resp.status_code,
            detail=f"{msg}. For private repos or higher rate limits, set GITHUB_TOKEN in .env.",
        )
    resp.raise_for_status()
    data = resp.json()

    decoded = ""
    if req.action == "get_file" and isinstance(data, dict) and data.get("content"):
        try:
            decoded = base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        except Exception:
            decoded = ""

    return {
        "repo": req.repo,
        "action": req.action,
        "authenticated": bool(token),
        "data": data,
        "decoded_content": decoded,
    }
