"""Provider-independent LLM integration (Local, Gemini, OpenAI, Groq, Ollama)."""
import json
from typing import Any, Callable, Dict, List, Optional
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.core.security import deobfuscate_secret, redact_secrets
from backend.app.db.models import ModelConfiguration


class LLMGateway:
    """Unified async LLM gateway with tool-calling & structured-output interfaces."""

    async def resolve_config(
        self,
        db: AsyncSession,
        provider_override: Optional[str] = None,
        model_override: Optional[str] = None,
    ) -> Dict[str, Any]:
        if provider_override:
            res = await db.execute(
                select(ModelConfiguration).where(
                    ModelConfiguration.provider == provider_override
                )
            )
            cfg = res.scalar_one_or_none()
        else:
            res = await db.execute(
                select(ModelConfiguration).where(ModelConfiguration.is_active.is_(True))
            )
            cfg = res.scalar_one_or_none()

        if not cfg:
            return {
                "provider": "local",
                "model_name": model_override or "zenith-deterministic-v1",
                "base_url": None,
                "api_key": "",
                "temperature": 0.1,
                "max_tokens": 2048,
            }

        api_key = deobfuscate_secret(cfg.api_key_encrypted)
        if not api_key:
            env_keys = {
                "gemini": settings.gemini_api_key,
                "openai": settings.openai_api_key,
                "groq": settings.groq_api_key,
            }
            api_key = env_keys.get(cfg.provider, "")

        return {
            "provider": cfg.provider,
            "model_name": model_override or cfg.model_name,
            "base_url": cfg.base_url,
            "api_key": api_key,
            "temperature": cfg.temperature,
            "max_tokens": cfg.max_tokens,
        }

    async def complete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        config: Dict[str, Any],
        tools: Optional[List[Dict[str, Any]]] = None,
        json_schema: Optional[Dict[str, Any]] = None,
        fallback_fn: Optional[Callable[[], str]] = None,
    ) -> Dict[str, Any]:
        provider = config.get("provider", "local")
        model_name = config.get("model_name", "zenith-deterministic-v1")
        api_key = config.get("api_key", "")

        if provider == "local" or (provider in {"gemini", "openai", "groq"} and not api_key):
            text = fallback_fn() if fallback_fn else self._local_chat_reply(user_prompt)
            return {
                "text": text,
                "tool_calls": [],
                "provider_used": "local",
                "model_used": "zenith-deterministic-v1" if provider == "local" else f"local-fallback({provider})",
                "live_api": False,
            }

        try:
            if provider == "gemini":
                return await self._call_gemini(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    config=config,
                    tools=tools,
                    json_schema=json_schema,
                )
            if provider in {"openai", "groq"}:
                return await self._call_openai_compatible(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    config=config,
                    tools=tools,
                    json_schema=json_schema,
                )
            if provider == "ollama":
                return await self._call_ollama(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    config=config,
                    tools=tools,
                )
        except Exception as exc:
            safe_err = redact_secrets(str(exc))
            if fallback_fn:
                return {
                    "text": fallback_fn(),
                    "tool_calls": [],
                    "provider_used": "local",
                    "model_used": f"local-fallback({provider}:{type(exc).__name__})",
                    "live_api": False,
                    "error": safe_err,
                }
            raise type(exc)(safe_err) from None

        text = fallback_fn() if fallback_fn else self._local_chat_reply(user_prompt)
        return {
            "text": text,
            "tool_calls": [],
            "provider_used": "local",
            "model_used": "zenith-deterministic-v1",
            "live_api": False,
        }

    async def _call_gemini(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        config: Dict[str, Any],
        tools: Optional[List[Dict[str, Any]]],
        json_schema: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        model_name = config["model_name"]
        api_key = config["api_key"]
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent"
        )
        headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
        gen_cfg: Dict[str, Any] = {
            "temperature": config.get("temperature", 0.1),
            "maxOutputTokens": config.get("max_tokens", 2048),
        }
        if json_schema:
            gen_cfg["responseMimeType"] = "application/json"

        payload: Dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": gen_cfg,
        }
        if tools:
            payload["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": t["id"],
                            "description": t["description"],
                            "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                        }
                        for t in tools
                    ]
                }
            ]

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text_parts = [p["text"] for p in parts if "text" in p]
        tool_calls = [
            {"name": p["functionCall"]["name"], "arguments": p["functionCall"].get("args", {})}
            for p in parts
            if "functionCall" in p
        ]
        return {
            "text": "\n".join(text_parts).strip(),
            "tool_calls": tool_calls,
            "provider_used": "gemini",
            "model_used": model_name,
            "live_api": True,
        }

    async def _call_openai_compatible(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        config: Dict[str, Any],
        tools: Optional[List[Dict[str, Any]]],
        json_schema: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        provider = config["provider"]
        model_name = config["model_name"]
        base_url = config.get("base_url") or (
            "https://api.groq.com/openai/v1" if provider == "groq" else "https://api.openai.com/v1"
        )
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model_name,
            "temperature": config.get("temperature", 0.1),
            "max_tokens": config.get("max_tokens", 2048),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_schema:
            payload["response_format"] = {"type": "json_object"}
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["id"],
                        "description": t["description"],
                        "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                    },
                }
                for t in tools
            ]

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()

        msg = data["choices"][0]["message"]
        tool_calls = []
        for tc in msg.get("tool_calls", []) or []:
            raw_args = tc.get("function", {}).get("arguments", "{}")
            try:
                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except Exception:
                parsed_args = {}
            tool_calls.append({"name": tc["function"]["name"], "arguments": parsed_args})

        return {
            "text": (msg.get("content") or "").strip(),
            "tool_calls": tool_calls,
            "provider_used": provider,
            "model_used": model_name,
            "live_api": True,
        }

    async def _call_ollama(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        config: Dict[str, Any],
        tools: Optional[List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        base_url = config.get("base_url") or settings.ollama_base_url
        url = f"{base_url.rstrip('/')}/api/chat"
        payload: Dict[str, Any] = {
            "model": config["model_name"],
            "stream": False,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if tools:
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t["id"],
                        "description": t["description"],
                        "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                    },
                }
                for t in tools
            ]

        async with httpx.AsyncClient(timeout=45.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        msg = data.get("message", {})
        tool_calls = [
            {
                "name": tc["function"]["name"],
                "arguments": tc["function"].get("arguments", {}),
            }
            for tc in (msg.get("tool_calls") or [])
        ]
        return {
            "text": (msg.get("content") or "").strip(),
            "tool_calls": tool_calls,
            "provider_used": "ollama",
            "model_used": config["model_name"],
            "live_api": True,
        }

    @staticmethod
    def _local_chat_reply(prompt: str) -> str:
        clean = prompt.strip()
        return (
            f"ZENITH AI (Local Deterministic Mode) received: \"{clean[:240]}\". "
            "For multi-step investigation, tool execution, or file/data analysis, switch to Agent Mode "
            "or run a structured plan via /api/agent/run."
        )


llm_gateway = LLMGateway()
