"""Modular Content Creator agents: ChatGPT Strategist, Google Flow, YouTube Publisher, and Studio Analytics."""
import json
import re
from typing import Any, Dict, List

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent
from backend.app.ai.provider import llm_gateway
from backend.app.db.session import AsyncSessionLocal


class ContentStrategistAgent(BaseSpecializedAgent):
    """ChatGPT / LLM agent handling pre-Flow creative briefing and post-YouTube SEO metadata."""

    name = "ContentStrategistAgent"
    system_role = (
        "You are the ZENITH ContentStrategistAgent (ChatGPT Content Partner). "
        "Before video generation, craft a crisp creative brief and Google Flow visual prompt. "
        "After YouTube upload, craft high-CTR YouTube titles, SEO description, tags, and hashtags."
    )

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        mode = str((ctx.spec.get("input_params") or {}).get("mode") or "brief")

        # Prefer OpenAI (ChatGPT) if user configured OPENAI_API_KEY, otherwise active provider/local
        llm_cfg = ctx.llm_config
        async with AsyncSessionLocal() as db:
            openai_cfg = await llm_gateway.resolve_config(db, provider_override="openai")
            if openai_cfg.get("api_key"):
                llm_cfg = openai_cfg

        if mode == "metadata":
            return await self._generate_youtube_metadata(ctx, llm_cfg)
        return await self._generate_flow_brief(ctx, llm_cfg)

    async def _generate_flow_brief(
        self, ctx: AgentStepInput, llm_cfg: Dict[str, Any]
    ) -> Dict[str, Any]:
        goal = ctx.task.goal.strip()
        topic = re.sub(
            r"(?i)^(create|make|generate|publish|post)\s+(and\s+\w+\s+)?(an?\s+)?(ai[- ]generated\s+)?(youtube\s+)?video\s*(about|on|for)?\s*",
            "",
            goal,
        ).strip() or goal
        is_short = any(k in goal.lower() for k in ("short", "reel", "9:16", "vertical", "tiktok"))
        duration = 15 if "15" in goal else (5 if "5s" in goal.lower() else 10)
        aspect_ratio = "9:16" if is_short else "16:9"

        def _local_brief() -> str:
            return json.dumps(
                {
                    "content_type": "YouTube Short" if is_short else "Explainer Video",
                    "target_audience": "Tech-curious learners & creators",
                    "duration_seconds": duration,
                    "aspect_ratio": aspect_ratio,
                    "visual_prompt": (
                        f"Ultra-clean cinematic motion graphics explaining '{topic[:120]}', "
                        "smooth camera pan, high-contrast lighting, crisp 3D visual metaphors, studio grade."
                    ),
                    "script_outline": [
                        f"0-3s Hook: Compelling visual question introducing {topic[:60]}",
                        f"3-{max(4, duration - 2)}s Core Story: Clear animated breakdown of key insight",
                        f"{max(4, duration - 2)}-{duration}s CTA: Key takeaway + subscribe prompt",
                    ],
                }
            )

        prompt = (
            f"User Content Goal: {goal}\n"
            "Return JSON with keys: content_type, target_audience, duration_seconds (int 5-15), "
            "aspect_ratio ('16:9' or '9:16'), visual_prompt (detailed prompt for Google Flow video generator), "
            "script_outline (list of 3 short strings)."
        )
        llm_res = await llm_gateway.complete(
            system_prompt=self.system_role,
            user_prompt=prompt,
            config=llm_cfg,
            json_schema={"type": "object"},
            fallback_fn=_local_brief,
        )
        try:
            brief = json.loads(llm_res["text"])
        except Exception:
            brief = json.loads(_local_brief())

        summary = (
            f"**ChatGPT Creative Brief ({brief.get('content_type', 'Video')}, "
            f"{brief.get('duration_seconds', duration)}s, {brief.get('aspect_ratio', aspect_ratio)}):**\n"
            f"- **Google Flow Visual Prompt:** {brief.get('visual_prompt')}\n"
            + "\n".join(f"- {line}" for line in (brief.get("script_outline") or []))
        )
        return {
            "ok": True,
            "agent": self.name,
            "mode": "brief",
            "brief": brief,
            "visual_prompt": brief.get("visual_prompt", topic),
            "duration": int(brief.get("duration_seconds") or duration),
            "aspect_ratio": str(brief.get("aspect_ratio") or aspect_ratio),
            "summary": summary,
            "provider_used": llm_res["provider_used"],
            "model_used": llm_res["model_used"],
            "evidence": [f"Prepared Google Flow prompt ({brief.get('aspect_ratio', aspect_ratio)})"],
        }

    async def _generate_youtube_metadata(
        self, ctx: AgentStepInput, llm_cfg: Dict[str, Any]
    ) -> Dict[str, Any]:
        goal = ctx.task.goal.strip()
        yt_info: Dict[str, Any] = {}
        brief_info: Dict[str, Any] = {}
        for prev in ctx.prior_results.values():
            if prev.get("video_id"):
                yt_info = prev
            if prev.get("brief"):
                brief_info = prev["brief"]

        clean_topic = re.sub(
            r"(?i)^(create|make|generate|publish|post)\s+(and\s+\w+\s+)?(an?\s+)?(ai[- ]generated\s+)?(youtube\s+)?video\s*(about|on|for)?\s*",
            "",
            goal,
        ).strip() or "AI Video"
        short_title = clean_topic[:65].strip().title()

        def _local_meta() -> str:
            return json.dumps(
                {
                    "best_title": f"{short_title} Explained in {brief_info.get('duration_seconds', 10)} Seconds",
                    "alternative_titles": [
                        f"How {short_title} Actually Works (Visual Guide)",
                        f"{short_title}: What You Need to Know Today",
                        f"Inside {short_title} — AI Visual Breakdown",
                    ],
                    "seo_description": (
                        f"In this AI-crafted visual breakdown, we explore {clean_topic}.\n\n"
                        f"Generated with Google Flow and orchestrated autonomously by ZENITH AI.\n\n"
                        "Key Highlights:\n"
                        "- Visual introduction & core mechanism\n"
                        "- Real-world takeaway in seconds\n\n"
                        "#AI #GoogleFlow #YouTube #Automation #ZenithAI"
                    ),
                    "tags": [short_title.lower(), "ai video", "google flow", "explainer", "zenith ai"],
                }
            )

        prompt = (
            f"User Goal: {goal}\n"
            f"Uploaded YouTube Video ID: {yt_info.get('video_id', 'pending')}\n"
            f"Video Brief: {brief_info}\n"
            "Return JSON with keys: best_title, alternative_titles (list of 3 strings), "
            "seo_description (string), tags (list of strings)."
        )
        llm_res = await llm_gateway.complete(
            system_prompt=self.system_role,
            user_prompt=prompt,
            config=llm_cfg,
            json_schema={"type": "object"},
            fallback_fn=_local_meta,
        )
        try:
            meta = json.loads(llm_res["text"])
        except Exception:
            meta = json.loads(_local_meta())

        alt_lines = "\n".join(f"  - {t}" for t in (meta.get("alternative_titles") or [])[:3])
        summary = (
            f"**ChatGPT YouTube Title & Description Pack:**\n"
            f"- **Primary Title:** {meta.get('best_title')}\n"
            f"- **Alternative Titles:**\n{alt_lines}\n"
            f"- **Tags:** {', '.join(meta.get('tags') or [])}\n"
            f"- **Description:**\n{meta.get('seo_description')}"
        )
        return {
            "ok": True,
            "agent": self.name,
            "mode": "metadata",
            "metadata": meta,
            "best_title": meta.get("best_title", short_title),
            "seo_description": meta.get("seo_description", ""),
            "tags": meta.get("tags", []),
            "summary": summary,
            "provider_used": llm_res["provider_used"],
            "model_used": llm_res["model_used"],
            "evidence": [f"Generated YouTube SEO title '{meta.get('best_title')}' & tags"],
        }


class GoogleFlowAgent(BaseSpecializedAgent):
    """Generates AI video via Google Flow using ChatGPT's visual prompt."""

    name = "GoogleFlowAgent"
    system_role = (
        "You are the ZENITH GoogleFlowAgent. Execute AI video generation using the exact "
        "creative prompt and parameters dispatched by the Orchestrator."
    )

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        extra_args: Dict[str, Any] = {}
        for prev in ctx.prior_results.values():
            if prev.get("visual_prompt"):
                extra_args["visual_prompt"] = prev["visual_prompt"]
                extra_args["prompt"] = prev["visual_prompt"]
                extra_args["duration"] = prev.get("duration", 10)
                extra_args["aspect_ratio"] = prev.get("aspect_ratio", "16:9")

        tool_outputs = await self.run_selected_tools(ctx, extra_args=extra_args)
        disconnected = [t for t in tool_outputs if t.get("disconnected")]
        if disconnected:
            return {
                "ok": False,
                "non_retryable": True,
                "disconnected": True,
                "agent": self.name,
                "error": disconnected[0].get("error"),
                "tool_outputs": tool_outputs,
            }
        failed = [t for t in tool_outputs if not t.get("ok")]
        if failed:
            return {
                "ok": False,
                "non_retryable": bool(failed[0].get("non_retryable")),
                "agent": self.name,
                "error": failed[0].get("error", "Google Flow video generation failed"),
                "tool_outputs": tool_outputs,
            }

        out = tool_outputs[0]
        scenes = out.get("scenes") or []
        scene_lines = "\n".join(f"- `{sc['second']}` **{sc['shot']}**: {sc['visual']}" for sc in scenes)
        summary = (
            f"**Google Flow Video Generated:** `{out.get('video_path')}` "
            f"({out.get('duration_seconds', 10)}s, {out.get('aspect_ratio', '16:9')}, {out.get('resolution', '1080p')})"
            + (f"\n{scene_lines}" if scene_lines else "")
        )
        return {
            "ok": True,
            "agent": self.name,
            "video_path": out.get("video_path"),
            "duration_seconds": out.get("duration_seconds"),
            "aspect_ratio": out.get("aspect_ratio"),
            "resolution": out.get("resolution"),
            "scenes": scenes,
            "simulated": bool(out.get("simulated", False)),
            "tool_outputs": tool_outputs,
            "summary": summary,
            "evidence": [f"Video artifact saved at {out.get('video_path')}"],
        }


class YouTubePublisherAgent(BaseSpecializedAgent):
    """Publishes the Orchestrator-supplied video to YouTube after user approval."""

    name = "YouTubePublisherAgent"
    system_role = (
        "You are the ZENITH YouTubePublisherAgent. Publish Orchestrator-approved videos "
        "to YouTube and report the video ID and Studio URL."
    )

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        extra_args: Dict[str, Any] = {"privacy_status": "unlisted"}
        for prev in ctx.prior_results.values():
            if prev.get("video_path"):
                extra_args["video_path"] = prev["video_path"]
            if prev.get("best_title"):
                extra_args["title"] = prev["best_title"]

        tool_outputs = await self.run_selected_tools(ctx, extra_args=extra_args)
        disconnected = [t for t in tool_outputs if t.get("disconnected")]
        if disconnected:
            return {
                "ok": False,
                "non_retryable": True,
                "disconnected": True,
                "agent": self.name,
                "error": disconnected[0].get("error"),
                "tool_outputs": tool_outputs,
            }
        failed = [t for t in tool_outputs if not t.get("ok")]
        if failed:
            return {
                "ok": False,
                "non_retryable": bool(failed[0].get("non_retryable")),
                "agent": self.name,
                "error": failed[0].get("error", "YouTube publish failed"),
                "tool_outputs": tool_outputs,
            }

        out = tool_outputs[0]
        summary = (
            f"**YouTube Video Published:** {out.get('youtube_url')} "
            f"(ID: `{out.get('video_id')}`, visibility: `{out.get('privacy_status', 'unlisted')}`)"
        )
        return {
            "ok": True,
            "agent": self.name,
            "video_id": out.get("video_id"),
            "youtube_url": out.get("youtube_url"),
            "studio_url": out.get("studio_url"),
            "privacy_status": out.get("privacy_status"),
            "simulated": bool(out.get("simulated", False)),
            "tool_outputs": tool_outputs,
            "summary": summary,
            "evidence": [f"Published to {out.get('youtube_url')}"],
        }


class YouTubeStudioAgent(BaseSpecializedAgent):
    """Retrieves Google/YouTube Studio analytics and confirms applied title/description."""

    name = "YouTubeStudioAgent"
    system_role = (
        "You are the ZENITH YouTubeStudioAgent. Fetch YouTube/Google Studio analytics for the "
        "published video and return verified performance metrics and retention charts."
    )

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        video_id = ""
        youtube_url = ""
        studio_url = ""
        best_title = ""
        for prev in ctx.prior_results.values():
            if prev.get("video_id"):
                video_id = prev["video_id"]
                youtube_url = prev.get("youtube_url", "")
                studio_url = prev.get("studio_url", "")
            if prev.get("best_title"):
                best_title = prev["best_title"]

        tool_outputs = await self.run_selected_tools(ctx, extra_args={"video_id": video_id})
        disconnected = [t for t in tool_outputs if t.get("disconnected")]
        if disconnected:
            return {
                "ok": False,
                "non_retryable": True,
                "disconnected": True,
                "agent": self.name,
                "error": disconnected[0].get("error"),
                "tool_outputs": tool_outputs,
            }
        failed = [t for t in tool_outputs if not t.get("ok")]
        if failed:
            return {
                "ok": False,
                "non_retryable": bool(failed[0].get("non_retryable")),
                "agent": self.name,
                "error": failed[0].get("error", "YouTube Studio analytics fetch failed"),
                "tool_outputs": tool_outputs,
            }

        out = tool_outputs[0]
        metrics = out.get("metrics") or {}
        chart = out.get("chart")
        summary = (
            f"**Google / YouTube Studio Analytics (`{video_id}`):**\n"
            f"- **Studio Dashboard:** {studio_url or 'https://studio.youtube.com'}\n"
            + (f"- **Applied Video Title:** {best_title}\n" if best_title else "")
            + (f"- **Watch Link:** {youtube_url}\n" if youtube_url else "")
            + (
                f"- **Views:** {metrics.get('views', 0)} · **Impressions:** {metrics.get('impressions', 0)} · "
                f"**CTR:** {metrics.get('ctr_percent', 0)}% · **Watch Time:** {metrics.get('watch_time_hours', 0)}h · "
                f"**Avg View:** {metrics.get('avg_view_duration_sec', 0)}s"
                if metrics
                else out.get("summary", "")
            )
        )
        return {
            "ok": True,
            "agent": self.name,
            "video_id": video_id,
            "youtube_url": youtube_url,
            "studio_url": studio_url,
            "metrics": metrics,
            "charts": [chart] if chart else [],
            "simulated": bool(out.get("simulated", False)),
            "tool_outputs": tool_outputs,
            "summary": summary,
            "evidence": [out.get("summary", "Fetched Studio analytics")],
        }
