"""Simulated tool adapters for safe end-to-end testing before live API credentials exist."""
from datetime import datetime, timezone
import json
import re
from typing import Any, Dict

from backend.app.config import WORKSPACE_SANDBOX_DIR
from backend.app.core.security import resolve_safe_path


def run_simulated_tool(tool_id: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Executes a clearly marked simulated tool response matching output schemas."""
    now = datetime.now(timezone.utc).isoformat()
    goal_or_query = str(arguments.get("query") or arguments.get("goal") or "general query")

    if tool_id == "web_research":
        q_lower = goal_or_query.lower()
        if "internship" in q_lower:
            results = [
                {
                    "title": "AI Engineering Summer Internship — OpenTech Labs (Simulated)",
                    "url": "https://example.org/internships/opentech-ai",
                    "snippet": "Requires Python, FastAPI/PyTorch fundamentals, open to CS/AI students. Deadline: Jan 31.",
                    "reliability": "simulated_reference",
                },
                {
                    "title": "Applied ML & Backend Intern — CloudForge Systems (Simulated)",
                    "url": "https://example.org/internships/cloudforge-ml",
                    "snippet": "Focuses on LLM evaluation, PostgreSQL, and TypeScript dashboards. Remote/Hybrid.",
                    "reliability": "simulated_reference",
                },
                {
                    "title": "Research Engineering Intern — VectorScale AI (Simulated)",
                    "url": "https://example.org/internships/vectorscale",
                    "snippet": "Covers RAG pipelines, pgvector indexing, and automated test suites.",
                    "reliability": "simulated_reference",
                },
            ]
        else:
            results = [
                {
                    "title": f"Simulated Research Source 1 for '{goal_or_query[:60]}'",
                    "url": "https://example.org/research/source-1",
                    "snippet": f"Structured overview and benchmark comparison regarding {goal_or_query[:90]}.",
                    "reliability": "simulated_reference",
                },
                {
                    "title": f"Simulated Research Source 2 for '{goal_or_query[:60]}'",
                    "url": "https://example.org/research/source-2",
                    "snippet": "Independent technical analysis highlighting constraints and best practices.",
                    "reliability": "simulated_reference",
                },
            ]
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated web research returned {len(results)} source(s) for '{goal_or_query[:70]}'.",
            "results": results,
            "retrieved_at": now,
        }

    if tool_id == "gmail_draft":
        to_addr = arguments.get("to") or "recipient@example.org"
        subject = arguments.get("subject") or f"Draft: {goal_or_query[:60]}"
        body = arguments.get("body") or (
            f"Hello,\n\nHere is the prepared update regarding: {goal_or_query}.\n\nBest regards,\nZENITH AI Draft"
        )
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Created simulated Gmail draft to '{to_addr}' with subject '{subject}'.",
            "draft": {"id": "draft_sim_001", "to": to_addr, "subject": subject, "body": body, "sent": False},
        }

    if tool_id == "gmail_send":
        to_addr = arguments.get("to") or "recipient@example.org"
        subject = arguments.get("subject") or f"Update: {goal_or_query[:60]}"
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated email dispatch to '{to_addr}' ('{subject}') after approval.",
            "message_id": "msg_sim_sent_001",
            "to": to_addr,
            "subject": subject,
            "sent_at": now,
        }

    if tool_id == "google_calendar":
        title = arguments.get("title") or f"Focus Session: {goal_or_query[:50]}"
        start_time = arguments.get("start_time") or "2026-12-10T10:00:00Z"
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated calendar event '{title}' prepared for {start_time}.",
            "event": {"id": "evt_sim_001", "title": title, "start_time": start_time, "status": "tentative_simulated"},
        }

    if tool_id == "github_api":
        repo = arguments.get("repo") or "zenith-ai/workspace"
        action = arguments.get("action") or "inspect_issues"
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated GitHub '{action}' executed on '{repo}'.",
            "repo": repo,
            "action": action,
            "items": [
                {"number": 42, "title": "Add agent verification benchmarks", "state": "open"},
                {"number": 43, "title": "Harden sandbox permission audit logs", "state": "open"},
            ],
        }

    if tool_id == "postgres_query":
        sql = str(arguments.get("sql") or "SELECT table_name FROM information_schema.tables LIMIT 5")
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated PostgreSQL read-only query returned 2 rows for: {sql[:80]}",
            "rows": [
                {"table_name": "agent_tasks", "estimated_rows": 12},
                {"table_name": "knowledge_chunks", "estimated_rows": 48},
            ],
            "row_count": 2,
        }

    if tool_id == "google_flow":
        prompt = str(arguments.get("visual_prompt") or arguments.get("prompt") or goal_or_query)
        duration = int(arguments.get("duration") or 10)
        aspect_ratio = str(arguments.get("aspect_ratio") or "16:9")
        slug = re.sub(r"[^a-z0-9]+", "_", prompt.lower())[:28].strip("_") or "flow_video"
        rel_storyboard = f"videos/{slug}_preview.json"
        safe_path = resolve_safe_path(rel_storyboard, WORKSPACE_SANDBOX_DIR)
        safe_path.parent.mkdir(parents=True, exist_ok=True)
        scenes = [
            {"second": "0-3s", "shot": "Opening Hook", "visual": f"Dynamic cinematic intro: {prompt[:80]}"},
            {"second": f"3-{max(4, duration - 3)}s", "shot": "Core Narrative", "visual": f"Clean visual demonstration for {goal_or_query[:70]}"},
            {"second": f"{max(4, duration - 3)}-{duration}s", "shot": "Outro & CTA", "visual": "Branded end card with subscribe & topic takeaway"},
        ]
        manifest = {
            "simulated": True,
            "generator": "Google Flow (Simulated Sandbox)",
            "visual_prompt": prompt,
            "duration_seconds": duration,
            "aspect_ratio": aspect_ratio,
            "resolution": "1080p",
            "scenes": scenes,
            "created_at": now,
        }
        safe_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated Google Flow generated {duration}s ({aspect_ratio}, 1080p) video storyboard at '{rel_storyboard}'.",
            "video_path": rel_storyboard,
            "duration_seconds": duration,
            "aspect_ratio": aspect_ratio,
            "resolution": "1080p",
            "scenes": scenes,
            "created_at": now,
        }

    if tool_id == "youtube_upload":
        title = str(arguments.get("title") or f"Draft Upload: {goal_or_query[:60]}")
        video_path = str(arguments.get("video_path") or "videos/flow_video_preview.json")
        privacy = str(arguments.get("privacy_status") or "unlisted")
        vid_id = "simYT_" + re.sub(r"[^A-Za-z0-9]", "", now)[-8:]
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated YouTube publish succeeded ({privacy}) -> video ID '{vid_id}'.",
            "video_id": vid_id,
            "video_path": video_path,
            "title": title,
            "privacy_status": privacy,
            "youtube_url": f"https://youtube.com/watch?v={vid_id}",
            "studio_url": f"https://studio.youtube.com/video/{vid_id}/analytics/tab-overview",
            "published_at": now,
        }

    if tool_id == "youtube_studio_analytics":
        vid_id = str(arguments.get("video_id") or "simYT_demo")
        metrics = {
            "views": 1420,
            "impressions": 18500,
            "ctr_percent": 7.68,
            "watch_time_hours": 39.4,
            "avg_view_duration_sec": 8.4,
            "likes": 128,
            "comments": 19,
        }
        chart = {
            "type": "bar",
            "title": f"Google/YouTube Studio Retention & Engagement ({vid_id})",
            "labels": ["0-25% Hook", "25-50% Body", "50-75% Climax", "75-100% CTA"],
            "series_name": "Audience Retention (%)",
            "values": [94, 81, 72, 64],
        }
        return {
            "ok": True,
            "simulated": True,
            "summary": (
                f"Simulated YouTube Studio analytics for '{vid_id}': "
                f"{metrics['views']} views, {metrics['impressions']} impressions, "
                f"{metrics['ctr_percent']}% CTR, {metrics['watch_time_hours']}h watch time."
            ),
            "video_id": vid_id,
            "metrics": metrics,
            "chart": chart,
            "retrieved_at": now,
        }

    if tool_id in ("custom_rest_api", "mcp_gateway"):
        return {
            "ok": True,
            "simulated": True,
            "summary": f"Simulated {tool_id} execution succeeded for payload keys {list(arguments.keys())}.",
            "data": {"echo": arguments, "timestamp": now},
        }

    return {
        "ok": True,
        "simulated": True,
        "summary": f"Simulated execution completed for tool '{tool_id}'.",
        "data": {"arguments": arguments, "timestamp": now},
    }
