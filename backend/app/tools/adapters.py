"""Real external REST API integration adapters (Web Research, GitHub, Gmail, Calendar, Custom REST)."""
import base64
from email.message import EmailMessage
import ipaddress
import json
from typing import Any, Dict, Optional
from urllib.parse import urlparse

import httpx

from backend.app.config import settings
from backend.app.core.security import deobfuscate_secret
from backend.app.db.models import ToolConnection


def validate_safe_external_url(url: str, *, allow_local: bool = False) -> str:
    """Validates HTTP(S) scheme and blocks private, loopback, and cloud metadata SSRF targets."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Only valid http:// or https:// URLs are permitted.")
    host = (parsed.hostname or "").lower()
    if host in ("169.254.169.254", "metadata.google.internal"):
        raise PermissionError("Access to cloud metadata endpoint is blocked by security policy.")
    if not allow_local and (
        host in ("localhost", "0.0.0.0")
        or host.endswith(".local")
        or host.endswith(".internal")
    ):
        raise PermissionError("Localhost and internal hostnames are blocked by SSRF security policy.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_link_local or (
            not allow_local
            and (ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_multicast)
        ):
            raise PermissionError("Private, loopback, or link-local IP addresses are blocked by security policy.")
    except ValueError:
        pass
    return url.strip()


async def dispatch_external_rest(
    *,
    tool_id: str,
    conn: Optional[ToolConnection],
    arguments: Dict[str, Any],
) -> Dict[str, Any]:
    """Routes REST tool calls to specialized external service adapters."""
    if tool_id == "github_api":
        return await _call_github(conn, arguments)
    if tool_id in ("gmail_draft", "gmail_send"):
        return await _call_gmail(tool_id, conn, arguments)
    if tool_id == "google_calendar":
        return await _call_google_calendar(conn, arguments)
    if tool_id == "web_research":
        return await _call_web_research(conn, arguments)
    if tool_id == "google_flow":
        return await _call_google_flow(conn, arguments)
    if tool_id == "youtube_upload":
        return await _call_youtube_upload(conn, arguments)
    if tool_id == "youtube_studio_analytics":
        return await _call_youtube_studio_analytics(conn, arguments)
    return await _call_custom_rest(conn, arguments)


async def _call_web_research(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    query = str(arguments.get("query") or arguments.get("goal") or "").strip()
    if not query:
        return {"ok": False, "non_retryable": True, "error": "Search query is required"}

    endpoint = conn.endpoint_url if conn and conn.endpoint_url else "https://api.duckduckgo.com/"
    safe_url = validate_safe_external_url(endpoint)

    async with httpx.AsyncClient(timeout=15.0) as client:
        if "duckduckgo.com" in safe_url:
            resp = await client.get(
                safe_url,
                params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            )
            resp.raise_for_status()
            data = resp.json()
            results = []
            if data.get("AbstractText"):
                results.append(
                    {
                        "title": data.get("Heading") or query,
                        "url": data.get("AbstractURL") or safe_url,
                        "snippet": data["AbstractText"],
                        "reliability": "external_api",
                    }
                )
            for topic in (data.get("RelatedTopics") or [])[:5]:
                if isinstance(topic, dict) and topic.get("Text"):
                    results.append(
                        {
                            "title": topic["Text"][:80],
                            "url": topic.get("FirstURL") or safe_url,
                            "snippet": topic["Text"],
                            "reliability": "external_api",
                        }
                    )
            if not results:
                return {
                    "ok": False,
                    "error": "Web search returned HTTP 200 but zero substantive results for this query.",
                }
            return {
                "ok": True,
                "simulated": False,
                "summary": f"Web research retrieved {len(results)} external source(s) for '{query[:60]}'.",
                "results": results,
            }

        resp = await client.get(safe_url, params={"q": query})
        resp.raise_for_status()
        if not resp.text.strip():
            return {"ok": False, "error": "Custom search endpoint returned empty response"}
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Web research query to {safe_url} succeeded.",
            "results": resp.json() if resp.headers.get("content-type", "").startswith("application/json") else [{"snippet": resp.text[:1500], "url": safe_url, "title": query}],
        }


async def _call_github(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    meta = (conn.config_meta if conn else None) or {}
    raw_token = settings.github_token or str(meta.get("token", ""))
    token = deobfuscate_secret(raw_token) if raw_token.startswith("fernet:") else raw_token
    if not token:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "GITHUB_TOKEN is not configured. Set GITHUB_TOKEN in .env or enable Simulated Mode.",
        }
    repo = str(arguments.get("repo") or "").strip()
    if not repo or "/" not in repo:
        return {
            "ok": False,
            "non_retryable": True,
            "error": "Repository in 'owner/repo' format is required for github_api.",
        }
    action = str(arguments.get("action") or "list_issues")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    base = "https://api.github.com"
    async with httpx.AsyncClient(timeout=15.0) as client:
        if action == "get_repo":
            resp = await client.get(f"{base}/repos/{repo}", headers=headers)
        elif action == "list_pulls":
            resp = await client.get(f"{base}/repos/{repo}/pulls", headers=headers, params={"per_page": 10})
        elif action == "list_commits":
            resp = await client.get(f"{base}/repos/{repo}/commits", headers=headers, params={"per_page": 10})
        elif action == "get_tree":
            branch = str(arguments.get("branch") or "main")
            resp = await client.get(f"{base}/repos/{repo}/git/trees/{branch}", headers=headers, params={"recursive": "1"})
        elif action == "get_file":
            file_path = str(arguments.get("path") or "README.md").lstrip("/")
            resp = await client.get(f"{base}/repos/{repo}/contents/{file_path}", headers=headers)
        else:
            resp = await client.get(f"{base}/repos/{repo}/issues", headers=headers, params={"per_page": 10})
        resp.raise_for_status()
        data = resp.json()
        return {
            "ok": True,
            "simulated": False,
            "summary": f"GitHub '{action}' on '{repo}' succeeded.",
            "data": data,
        }


async def _call_gmail(
    tool_id: str, conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    meta = (conn.config_meta if conn else None) or {}
    raw_tok = str(meta.get("oauth_access_token") or "")
    access_token = deobfuscate_secret(raw_tok) if raw_tok.startswith("fernet:") else raw_tok
    if not access_token:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "Gmail OAuth access token not configured. Connect OAuth or enable Simulated Mode.",
        }
    to_addr = str(arguments.get("to") or "").strip()
    subject = str(arguments.get("subject") or "ZENITH AI Message").strip()
    body = str(arguments.get("body") or "").strip()
    if not to_addr or not body:
        return {"ok": False, "non_retryable": True, "error": "'to' and 'body' are required for Gmail."}

    msg = EmailMessage()
    msg["To"] = to_addr
    msg["Subject"] = subject
    msg.set_content(body)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    endpoint = (
        "https://gmail.googleapis.com/gmail/v1/users/me/drafts"
        if tool_id == "gmail_draft"
        else "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
    )
    payload = {"message": {"raw": raw}} if tool_id == "gmail_draft" else {"raw": raw}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Gmail '{tool_id}' succeeded for '{to_addr}'.",
            "data": data,
        }


async def _call_google_calendar(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    meta = (conn.config_meta if conn else None) or {}
    raw_tok = str(meta.get("oauth_access_token") or "")
    access_token = deobfuscate_secret(raw_tok) if raw_tok.startswith("fernet:") else raw_tok
    if not access_token:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "Google Calendar OAuth access token not configured. Connect OAuth or enable Simulated Mode.",
        }
    action = str(arguments.get("action") or "list_events")
    headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}
    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
    async with httpx.AsyncClient(timeout=15.0) as client:
        if action == "create_event":
            event_body = {
                "summary": arguments.get("title") or "ZENITH Scheduled Event",
                "start": {"dateTime": arguments.get("start_time")},
                "end": {"dateTime": arguments.get("end_time") or arguments.get("start_time")},
            }
            resp = await client.post(url, headers=headers, json=event_body)
        else:
            resp = await client.get(url, headers=headers, params={"maxResults": 10, "singleEvents": True})
        resp.raise_for_status()
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Google Calendar '{action}' succeeded.",
            "data": resp.json(),
        }


async def _call_custom_rest(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    if not conn or not conn.endpoint_url:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "REST endpoint URL is not configured for this tool.",
        }
    safe_url = validate_safe_external_url(conn.endpoint_url)
    path = str(arguments.get("path") or "").lstrip("/")
    target = f"{safe_url.rstrip('/')}/{path}" if path else safe_url
    method = str(arguments.get("method") or "GET").upper()
    if method not in ("GET", "POST", "PUT"):
        return {"ok": False, "non_retryable": True, "error": f"Unsupported HTTP method '{method}'"}

    async with httpx.AsyncClient(timeout=15.0) as client:
        if method == "GET":
            resp = await client.get(target, params=arguments.get("params") or {})
        elif method == "POST":
            resp = await client.post(target, json=arguments.get("payload") or arguments)
        else:
            resp = await client.put(target, json=arguments.get("payload") or arguments)
        resp.raise_for_status()
        body = resp.text.strip()
        if not body:
            return {"ok": False, "error": f"HTTP {resp.status_code} returned empty payload."}
        try:
            parsed = json.loads(body)
        except Exception:
            parsed = {"raw_text": body[:2000]}
        return {
            "ok": True,
            "simulated": False,
            "summary": f"REST {method} {target} returned HTTP {resp.status_code}.",
            "data": parsed,
        }


async def _call_google_flow(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    import asyncio
    from pathlib import Path
    import re
    from backend.app.config import WORKSPACE_SANDBOX_DIR
    from backend.app.core.security import resolve_safe_path

    prompt = str(arguments.get("visual_prompt") or arguments.get("prompt") or arguments.get("goal") or "").strip()
    if not prompt:
        return {"ok": False, "non_retryable": True, "error": "Visual prompt is required for Google Flow."}

    # Allow custom REST Flow bridge if explicitly configured
    if conn and conn.endpoint_url:
        return await _call_custom_rest(conn, {"method": "POST", "payload": arguments})

    api_key = settings.gemini_api_key.strip()
    if not api_key:
        from backend.app.ai.provider import llm_gateway
        from backend.app.db.session import AsyncSessionLocal

        async with AsyncSessionLocal() as db:
            gem_cfg = await llm_gateway.resolve_config(db, provider_override="gemini")
            api_key = str(gem_cfg.get("api_key") or "").strip()

    if not api_key:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "GEMINI_API_KEY is not configured for live Google Flow / Veo video generation. Set GEMINI_API_KEY or enable Simulated Mode.",
        }

    duration = int(arguments.get("duration") or 10)
    aspect_ratio = str(arguments.get("aspect_ratio") or "16:9")
    slug = re.sub(r"[^a-z0-9]+", "_", prompt.lower())[:28].strip("_") or "flow"
    rel_out = f"videos/{slug}.mp4"
    out_path: Path = resolve_safe_path(rel_out, WORKSPACE_SANDBOX_DIR)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    def _run_omni_sync() -> str:
        from google import genai
        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(
            model="gemini-omni-1.2-flash",
            input=[{"type": "text", "text": prompt}],
            generation_config={"aspect_ratio": aspect_ratio, "duration_seconds": duration},
        )
        output_video = getattr(interaction, "output_video", None)
        if not output_video or not getattr(output_video, "uri", None):
            raise RuntimeError("Gemini Omni returned no output_video URI.")
        raw_bytes = client.files.download(file=output_video)
        out_path.write_bytes(raw_bytes)
        return rel_out

    try:
        saved_rel = await asyncio.to_thread(_run_omni_sync)
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Google Flow (Gemini Omni) generated video at '{saved_rel}'.",
            "video_path": saved_rel,
            "duration_seconds": duration,
            "aspect_ratio": aspect_ratio,
        }
    except Exception as exc:
        return {"ok": False, "error": f"Google Flow generation failed: {exc}"}


async def _call_youtube_upload(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    from pathlib import Path
    from backend.app.config import WORKSPACE_SANDBOX_DIR
    from backend.app.core.security import resolve_safe_path

    meta = (conn.config_meta if conn else None) or {}
    raw_tok = str(meta.get("oauth_access_token") or "")
    access_token = deobfuscate_secret(raw_tok) if raw_tok.startswith("fernet:") else raw_tok
    if not access_token:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "YouTube OAuth access token is not configured. Connect YouTube OAuth or enable Simulated Mode.",
        }

    video_rel = str(arguments.get("video_path") or "").strip()
    if not video_rel:
        return {"ok": False, "non_retryable": True, "error": "video_path is required to publish to YouTube."}
    video_file: Path = resolve_safe_path(video_rel, WORKSPACE_SANDBOX_DIR)
    if not video_file.exists():
        return {"ok": False, "non_retryable": True, "error": f"Video file '{video_rel}' not found in workspace sandbox."}

    metadata_body = {
        "snippet": {
            "title": str(arguments.get("title") or "ZENITH AI Generated Video")[:100],
            "description": str(arguments.get("description") or "Generated via Google Flow & ZENITH AI."),
            "categoryId": "28",
        },
        "status": {"privacyStatus": str(arguments.get("privacy_status") or "private")},
    }
    headers = {"Authorization": f"Bearer {access_token}"}
    async with httpx.AsyncClient(timeout=60.0) as client:
        init_resp = await client.post(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            headers={**headers, "Content-Type": "application/json"},
            json=metadata_body,
        )
        init_resp.raise_for_status()
        upload_url = init_resp.headers.get("Location")
        if not upload_url:
            return {"ok": False, "error": "YouTube upload did not return a resumable upload Location."}
        up_resp = await client.put(
            upload_url,
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "video/mp4"},
            content=video_file.read_bytes(),
        )
        up_resp.raise_for_status()
        data = up_resp.json()
        vid_id = data.get("id")
        if not vid_id:
            return {"ok": False, "error": "YouTube API returned HTTP 200 without a video id."}
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Published video to YouTube (id: {vid_id}).",
            "video_id": vid_id,
            "youtube_url": f"https://youtube.com/watch?v={vid_id}",
            "studio_url": f"https://studio.youtube.com/video/{vid_id}/analytics/tab-overview",
        }


async def _call_youtube_studio_analytics(
    conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    meta = (conn.config_meta if conn else None) or {}
    raw_tok = str(meta.get("oauth_access_token") or "")
    access_token = deobfuscate_secret(raw_tok) if raw_tok.startswith("fernet:") else raw_tok
    if not access_token:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "YouTube Studio OAuth access token is not configured. Connect OAuth or enable Simulated Mode.",
        }
    video_id = str(arguments.get("video_id") or "").strip()
    if not video_id:
        return {"ok": False, "non_retryable": True, "error": "video_id is required for Studio analytics."}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            "https://youtubeanalytics.googleapis.com/v2/reports",
            headers={"Authorization": f"Bearer {access_token}"},
            params={
                "ids": "channel==MINE",
                "metrics": "views,estimatedMinutesWatched,averageViewDuration,likes,comments",
                "filters": f"video=={video_id}",
                "startDate": "2026-01-01",
                "endDate": "2026-12-31",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Fetched live YouTube Studio analytics for video '{video_id}'.",
            "video_id": video_id,
            "data": data,
        }
