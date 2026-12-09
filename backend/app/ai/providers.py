"""OpenAI-compatible chat-completions provider (Gemini, Groq, OpenRouter, ... free tiers).

The rest of the AI code is written against the Anthropic Messages shape (system prompt, content
blocks, ``tool_use`` / ``tool_result``, ``output_config.format``). This adapter translates such a
request to ``POST {base_url}/chat/completions`` and translates the reply back into an object with
the same attributes (``content`` blocks, ``stop_reason``, ``model``). So the tool loop, the
structured-output calls and all validation run unchanged on any provider.
"""
from __future__ import annotations

import json
import logging
import re
import time
from types import SimpleNamespace
from typing import Any

import httpx2 as httpx

from ..config import settings

log = logging.getLogger("nexora.ai.providers")

STOP = {"tool_calls": "tool_use", "function_call": "tool_use", "length": "max_tokens",
        "content_filter": "refusal", "stop": "end_turn"}


class ProviderError(Exception):
    def __init__(self, status: int | None, message: str):
        super().__init__(message)
        self.status = status


def _block_get(block: Any, key: str, default: Any = None) -> Any:
    if isinstance(block, dict):
        return block.get(key, default)
    return getattr(block, key, default)


def to_openai_messages(system: str | None, messages: list[dict]) -> list[dict]:
    out: list[dict] = [{"role": "system", "content": system}] if system else []
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
            continue
        if m["role"] == "assistant":
            text = "\n".join(_block_get(b, "text", "") for b in content if _block_get(b, "type") == "text").strip()
            calls = []
            for b in content:
                if _block_get(b, "type") != "tool_use":
                    continue
                call = {"id": _block_get(b, "id"), "type": "function",
                        "function": {"name": _block_get(b, "name"),
                                     "arguments": json.dumps(_block_get(b, "input") or {}, ensure_ascii=False)}}
                # Provider-specific data that must be echoed back unchanged
                # (e.g. Gemini's extra_content.google.thought_signature).
                if _block_get(b, "extra_content"):
                    call["extra_content"] = _block_get(b, "extra_content")
                calls.append(call)
            msg: dict = {"role": "assistant", "content": text or None}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
        else:
            texts = []
            for b in content:
                if _block_get(b, "type") == "tool_result":
                    out.append({"role": "tool", "tool_call_id": _block_get(b, "tool_use_id"),
                                "content": str(_block_get(b, "content", ""))})
                elif _block_get(b, "type") == "text":
                    texts.append(_block_get(b, "text", ""))
            if texts:
                out.append({"role": "user", "content": "\n".join(texts)})
    return out


def to_openai_tools(tools: list[dict]) -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                              "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}}
            for t in tools]


def _strip_fences(text: str) -> str:
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    return m.group(1).strip() if m else text.strip()


def from_openai(data: dict, structured: bool) -> SimpleNamespace:
    choice = (data.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    blocks: list[SimpleNamespace] = []
    text = msg.get("content") or ""
    if isinstance(text, list):  # some providers return content parts
        text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    if text:
        blocks.append(SimpleNamespace(type="text", text=_strip_fences(text) if structured else text))
    for i, call in enumerate(msg.get("tool_calls") or []):
        fn = call.get("function") or {}
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        blocks.append(SimpleNamespace(type="tool_use", id=call.get("id") or f"call_{i}", name=fn.get("name", ""),
                                      input=args if isinstance(args, dict) else {},
                                      extra_content=call.get("extra_content")))
    stop = STOP.get(choice.get("finish_reason") or "stop", "end_turn")
    if any(b.type == "tool_use" for b in blocks):
        stop = "tool_use"
    return SimpleNamespace(content=blocks, stop_reason=stop, model=data.get("model") or settings.ai_model,
                           usage=data.get("usage"))


RETRY_STATUS = {429, 500, 502, 503, 504}
FALLBACK_STATUS = {404, 429, 500, 502, 503, 504}


class OpenAICompatClient:
    # Waits between attempts on temporary errors (free tiers return 503 "high demand" and 429 often).
    RETRY_DELAYS: tuple[float, ...] = (1.5, 3.0)

    def __init__(self, base_url: str, api_key: str, timeout: float = 60):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        self.timeout = timeout

    def _post(self, payload: dict) -> dict:
        try:
            r = httpx.post(self.url, json=payload, headers=self.headers, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise ProviderError(None, f"network error: {type(exc).__name__}") from None
        if r.status_code >= 400:
            raise ProviderError(r.status_code, r.text[:500])
        return r.json()

    def _send(self, payload: dict) -> dict:
        """POST with retries on temporary errors, then the same request on each fallback model."""
        models = [payload["model"], *[m for m in settings.ai_model_fallbacks if m != payload["model"]]]
        last: ProviderError | None = None
        for i, model in enumerate(models):
            body = {**payload, "model": model}
            for attempt in range(len(self.RETRY_DELAYS) + 1):
                try:
                    return self._post(body)
                except ProviderError as exc:
                    last = exc
                    temporary = exc.status is None or exc.status in RETRY_STATUS
                    if not temporary or attempt == len(self.RETRY_DELAYS):
                        break
                    log.info("Provider %s on %s; retrying", exc.status, model)
                    time.sleep(self.RETRY_DELAYS[attempt])
            if last is None or last.status not in FALLBACK_STATUS or i == len(models) - 1:
                break
            log.info("Model %s unavailable (%s); trying %s", model, last.status, models[i + 1])
        assert last is not None
        raise last

    def create(self, *, model: str, max_tokens: int, messages: list[dict], system: str | None = None,
               tools: list[dict] | None = None, output_config: dict | None = None, **_: Any) -> SimpleNamespace:
        fmt = (output_config or {}).get("format")
        sys_prompt = system or ""
        if fmt:
            # The schema also goes in the prompt: providers differ in how strictly they enforce it,
            # and the caller validates the result either way.
            sys_prompt += ("\n\nReply with one JSON object only, matching this JSON schema:\n"
                           + json.dumps(fmt["schema"], ensure_ascii=False))
        payload: dict = {"model": model, "messages": to_openai_messages(sys_prompt, messages),
                         "max_tokens": min(max_tokens, settings.ai_max_tokens)}
        if tools:
            payload["tools"] = to_openai_tools(tools)
        if fmt:
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "result", "schema": fmt["schema"], "strict": False}}
        try:
            data = self._send(payload)
        except ProviderError as exc:
            if not (fmt and exc.status == 400):
                raise
            # Some models reject json_schema (or parts of it); plain JSON mode is widely supported.
            log.info("Provider rejected json_schema; retrying with json_object")
            payload["response_format"] = {"type": "json_object"}
            data = self._send(payload)
        return from_openai(data, structured=bool(fmt))
