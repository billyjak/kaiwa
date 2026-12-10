import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .config import (
    MEMORY_EXTRACTION_SYSTEM_PROMPT,
    OLLAMA_BASE_URL,
    TRANSLATION_SYSTEM_PROMPT,
    VOICE_CHECK_SYSTEM_PROMPT,
    build_partner_system_prompt,
    build_tutor_system_prompt,
)


def _supports_think_flag(model: str) -> bool:
    lower = model.lower()
    return lower.startswith("qwen3") or "deepseek-r1" in lower


async def list_ollama_models() -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
        resp.raise_for_status()
        data = resp.json()
        models = []
        for m in data.get("models", []):
            models.append(
                {
                    "name": m.get("name", ""),
                    "size_gb": round(m.get("size", 0) / (1024**3), 1),
                }
            )
        return models


async def stream_partner_reply(
    model: str,
    partner_name: str,
    history: list[dict[str, str]],
    persona: dict[str, Any] | None = None,
    user_profile: dict[str, Any] | None = None,
    profile_facts: list[dict[str, Any]] | None = None,
    recent_summaries: list[dict[str, Any]] | None = None,
    fluency: dict[str, Any] | None = None,
    enable_thinking: bool = True,
) -> AsyncIterator[tuple[str, str]]:
    """Yields (kind, delta) tuples where kind is 'thinking' or 'content'."""
    system_prompt = build_partner_system_prompt(
        partner_name=partner_name,
        persona=persona,
        user_profile=user_profile,
        profile_facts=profile_facts,
        recent_summaries=recent_summaries,
        fluency=fluency,
    )
    messages = [{"role": "system", "content": system_prompt}, *history]

    use_think = enable_thinking and _supports_think_flag(model)
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": {
            "temperature": 0.85,
        },
    }
    if _supports_think_flag(model):
        payload["think"] = use_think

    timeout = httpx.Timeout(connect=10.0, read=180.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST", f"{OLLAMA_BASE_URL}/api/chat", json=payload
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                msg = chunk.get("message") or {}
                thinking = msg.get("thinking", "")
                if thinking:
                    yield ("thinking", thinking)
                content = msg.get("content", "")
                if content:
                    yield ("content", content)
                if chunk.get("done"):
                    break


async def translate_to_english(
    model: str,
    japanese_text: str,
    context_messages: list[dict[str, str]] | None = None,
) -> str:
    context_block = ""
    if context_messages:
        recent = context_messages[-4:]
        lines = []
        for m in recent:
            speaker = "User" if m["role"] == "user" else "Partner"
            lines.append(f"{speaker}: {m['content']}")
        context_block = (
            "Recent conversation context (for reference only, do NOT translate this):\n"
            + "\n".join(lines)
            + "\n\n"
        )

    user_prompt = (
        f"{context_block}Translate ONLY the following Japanese message into natural English:\n"
        f"{japanese_text}"
    )

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": TRANSLATION_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "options": {
            "temperature": 0.2,
        },
    }
    if _supports_think_flag(model):
        payload["think"] = False

    timeout = httpx.Timeout(connect=10.0, read=90.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {}).get("content", "").strip()


async def stream_tutor_reply(
    model: str,
    partner_name: str,
    persona: dict[str, Any] | None,
    conversation_context: list[dict[str, str]],
    target_message: dict[str, Any] | None,
    target_token: dict[str, Any] | None,
    tutor_history: list[dict[str, str]],
    draft_text: str | None = None,
    max_tokens: int = 240,
    enable_thinking: bool = True,
) -> AsyncIterator[tuple[str, str]]:
    """Yields (kind, delta) tuples where kind is 'thinking' or 'content'."""
    system_prompt = build_tutor_system_prompt(
        partner_name=partner_name,
        persona=persona,
        conversation_context=conversation_context,
        target_message=target_message,
        target_token=target_token,
        draft_text=draft_text,
    )
    messages = [{"role": "system", "content": system_prompt}, *tutor_history]

    use_think = enable_thinking and _supports_think_flag(model)
    # Qwen 3 thinking mode recommends temperature >= 0.6 / top_p 0.95 to avoid reasoning loops.
    options: dict[str, Any] = (
        {"temperature": 0.6, "top_p": 0.95} if use_think else {"temperature": 0.25}
    )
    # Only enforce a hard token cap in fast (non-thinking) mode; when thinking is ON,
    # Ollama counts reasoning + answer together, so capping can cut off the final answer.
    if not use_think:
        options["num_predict"] = max_tokens

    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": options,
    }
    if _supports_think_flag(model):
        payload["think"] = use_think

    timeout = httpx.Timeout(connect=10.0, read=180.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream(
            "POST", f"{OLLAMA_BASE_URL}/api/chat", json=payload
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                msg = chunk.get("message") or {}
                thinking = msg.get("thinking", "")
                if thinking:
                    yield ("thinking", thinking)
                content = msg.get("content", "")
                if content:
                    yield ("content", content)
                if chunk.get("done"):
                    break


async def extract_conversation_memory(
    model: str,
    partner_name: str,
    messages: list[dict[str, Any]],
    existing_facts: list[dict[str, Any]],
) -> dict[str, Any]:
    convo_lines = []
    for m in messages[-30:]:
        speaker = "User" if m["role"] == "user" else partner_name
        convo_lines.append(f"{speaker}: {m['raw_text']}")

    facts_lines = [
        f"- [{f.get('category', 'general')}] {f['fact']}" for f in existing_facts
    ]
    user_prompt = (
        "EXISTING_FACTS:\n"
        + ("\n".join(facts_lines) if facts_lines else "(none)")
        + "\n\nCONVERSATION:\n"
        + "\n".join(convo_lines)
    )

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": MEMORY_EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.1,
        },
    }
    if _supports_think_flag(model):
        payload["think"] = False

    timeout = httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
        resp.raise_for_status()
        raw = resp.json().get("message", {}).get("content", "").strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback if a model wrapped JSON in text
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            parsed = json.loads(raw[start : end + 1])
        else:
            return {"summary": "", "new_facts": []}

    summary = str(parsed.get("summary") or "").strip()
    new_facts = []
    for item in parsed.get("new_facts") or []:
        if isinstance(item, dict) and item.get("fact"):
            new_facts.append(
                {
                    "category": str(item.get("category") or "general").strip(),
                    "fact": str(item["fact"]).strip(),
                }
            )
    return {"summary": summary, "new_facts": new_facts}


async def check_spoken_japanese(
    model: str,
    partner_name: str,
    recent_context: list[dict[str, str]],
    spoken_text: str,
) -> dict[str, Any]:
    ctx_lines = []
    for m in recent_context[-6:]:
        speaker = "User" if m["role"] == "user" else partner_name
        ctx_lines.append(f"- {speaker}: {m['content']}")

    user_prompt = (
        "RECENT CONVERSATION:\n"
        + ("\n".join(ctx_lines) if ctx_lines else "(Start of conversation)")
        + f"\n\nSPOKEN JAPANESE TRANSCRIPT TO CHECK:\n{spoken_text}"
    )

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": VOICE_CHECK_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "format": "json",
        "options": {
            "temperature": 0.1,
        },
    }
    if _supports_think_flag(model):
        payload["think"] = False

    timeout = httpx.Timeout(connect=10.0, read=60.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
        resp.raise_for_status()
        raw = resp.json().get("message", {}).get("content", "").strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            parsed = json.loads(raw[start : end + 1])
        else:
            return {
                "makes_sense": True,
                "punctuated_japanese": spoken_text,
                "likely_meant": "",
                "suggested_japanese": spoken_text,
                "explanation": "",
            }

    return {
        "makes_sense": bool(parsed.get("makes_sense", True)),
        "punctuated_japanese": str(parsed.get("punctuated_japanese") or spoken_text).strip(),
        "likely_meant": str(parsed.get("likely_meant") or "").strip(),
        "suggested_japanese": str(parsed.get("suggested_japanese") or spoken_text).strip(),
        "explanation": str(parsed.get("explanation") or "").strip(),
    }
