"""LLM interface plus implementations: any OpenAI-compatible API (Groq by default) and a fake.

Every call asks for a single JSON object. Callers validate the result with Pydantic; the
provider only guarantees that the content parsed as JSON.
"""

import asyncio
import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Protocol

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


@dataclass
class LLMResult:
    data: dict[str, Any]
    model: str
    input_tokens: int
    output_tokens: int


class LLMError(Exception):
    """The call failed. Tokens may still have been used (see attributes)."""

    def __init__(self, message: str, *, input_tokens: int = 0, output_tokens: int = 0) -> None:
        super().__init__(message)
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class LLMRateLimited(LLMError):
    def __init__(self, retry_after: float) -> None:
        super().__init__(f"rate limited, retry after {retry_after:.0f}s")
        self.retry_after = retry_after


class LLMInvalidOutput(LLMError):
    pass


class LLMClient(Protocol):
    async def complete_json(
        self, *, purpose: str, model: str, system: str, user: str, max_tokens: int
    ) -> LLMResult: ...


class OpenAICompatibleLLM:
    """Chat Completions API with JSON mode (Groq, OpenRouter, OpenAI, ...)."""

    # Wait this long at most, inside a request, for a short rate-limit window to pass.
    MAX_INLINE_WAIT_SECONDS = 8.0

    def __init__(self, base_url: str, api_key: str, timeout: float = 60.0) -> None:
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}"}
        self._timeout = timeout

    async def complete_json(
        self, *, purpose: str, model: str, system: str, user: str, max_tokens: int
    ) -> LLMResult:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": max_tokens,
            "temperature": 0.3,
        }
        if model.startswith("openai/gpt-oss"):
            # Reasoning models: keep hidden reasoning short (tokens per minute are limited).
            body["reasoning_effort"] = "low"

        last_error: Exception | None = None
        for attempt in range(4):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    r = await client.post(self._url, headers=self._headers, json=body)
            except httpx.HTTPError as exc:
                last_error = exc
                await asyncio.sleep(2**attempt)
                continue

            if r.status_code == 429:
                retry_after = _retry_after_seconds(r)
                if retry_after <= self.MAX_INLINE_WAIT_SECONDS and attempt < 2:
                    await asyncio.sleep(retry_after + 0.5)
                    continue
                raise LLMRateLimited(retry_after)
            if r.status_code >= 500:
                last_error = LLMError(f"provider error HTTP {r.status_code}")
                await asyncio.sleep(2**attempt)
                continue
            if r.status_code >= 400:
                # Do not log the prompt: it can contain resume text or answers.
                raise LLMError(f"provider rejected request HTTP {r.status_code}: {r.text[:200]}")

            payload = r.json()
            usage = payload.get("usage") or {}
            tokens_in = int(usage.get("prompt_tokens") or 0)
            tokens_out = int(usage.get("completion_tokens") or 0)
            content = (payload.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            data = parse_json_object(content)
            if data is None:
                raise LLMInvalidOutput(
                    "model did not return a JSON object",
                    input_tokens=tokens_in,
                    output_tokens=tokens_out,
                )
            logger.info(
                "llm call",
                extra={"purpose": purpose, "model": model, "in": tokens_in, "out": tokens_out},
            )
            return LLMResult(data, payload.get("model", model), tokens_in, tokens_out)
        raise LLMError(f"provider unavailable: {last_error}")


def _retry_after_seconds(r: httpx.Response) -> float:
    value = r.headers.get("retry-after")
    try:
        return max(1.0, float(value)) if value else 30.0
    except ValueError:
        return 30.0


def parse_json_object(content: str) -> dict[str, Any] | None:
    """Parse a JSON object, tolerating code fences or reasoning text around it."""
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()
    for candidate in (content, _between_braces(content)):
        if not candidate:
            continue
        try:
            value = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    return None


def _between_braces(text: str) -> str:
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if 0 <= start < end else ""


# ---- Fake (tests and offline development) ---------------------------------------------------

Responder = Callable[[str, str, str], dict[str, Any] | Exception]


@dataclass
class FakeLLM:
    """Deterministic stand-in. `script[purpose]` holds queued responses (dicts or exceptions)
    used before falling back to the built-in behaviour for that purpose."""

    script: dict[str, list[dict[str, Any] | Exception]] = field(default_factory=dict)
    calls: list[dict[str, str]] = field(default_factory=list)

    async def complete_json(
        self, *, purpose: str, model: str, system: str, user: str, max_tokens: int
    ) -> LLMResult:
        self.calls.append({"purpose": purpose, "model": model, "system": system, "user": user})
        queued = self.script.get(purpose)
        if queued:
            item = queued.pop(0)
            if isinstance(item, Exception):
                raise item
            data = item
        else:
            data = _FAKE_BEHAVIOUR.get(purpose, lambda _u: {})(user)
        return LLMResult(data, f"fake/{model}", len(system + user) // 4, len(json.dumps(data)) // 4)


def _fake_plan(user: str) -> dict[str, Any]:
    m = re.search(r"exactly (\d+) questions", user)
    n = int(m.group(1)) if m else 6
    kinds = ["intro"] + ["technical"] * (n - 2) + ["scenario"]
    return {
        "questions": [
            {
                "kind": kinds[i],
                "skill": "communication" if kinds[i] == "intro" else "problem solving",
                "text": f"Question {i + 1}: tell me how you used your skills (part {i + 1}).",
                "followup": f"Could you give a concrete example for question {i + 1}?",
                "rubric": "Strong answers are specific, correct and explain trade-offs.",
            }
            for i in range(n)
        ]
    }


def _fake_score(user: str) -> dict[str, Any]:
    answers = re.findall(r"CANDIDATE: (.+)", user)
    quote = (answers[0] if answers else "")[:40].strip()
    dim = {"score": 70, "evidence": [quote] if quote else []}
    return {
        "dimension_scores": {
            "technical_knowledge": dim,
            "problem_solving": dim,
            "communication": dim,
            "relevance_to_role": dim,
        },
        "strengths": ["Gives concrete examples"],
        "concerns": ["Limited depth on trade-offs"],
        "summary": "A reasonable candidate with practical experience.",
    }


def _fake_resume(user: str) -> dict[str, Any]:
    known = ["Python", "SQL", "PyTorch", "React", "Java", "Flask", "Excel", "Docker"]
    return {
        "skills": [s for s in known if re.search(rf"\b{s}\b", user, re.I)],
        "education": [],
        "projects": [],
        "experience": [],
        "links": {},
    }


def _fake_followup(user: str) -> dict[str, Any]:
    return {"vague": len(user) < 400, "followup": "Can you be more specific?"}


_FAKE_BEHAVIOUR: dict[str, Callable[[str], dict[str, Any]]] = {
    "interview_plan": _fake_plan,
    "scoring": _fake_score,
    "resume_parse": _fake_resume,
    "followup": _fake_followup,
}


@lru_cache
def get_llm() -> LLMClient:
    s = get_settings()
    if s.llm_provider == "fake":
        return FakeLLM()
    if s.llm_provider in ("groq", "openai_compatible"):
        if not s.llm_api_key:
            raise RuntimeError("LLM_API_KEY is not set.")
        base = s.llm_base_url or (GROQ_BASE_URL if s.llm_provider == "groq" else "")
        if not base:
            raise RuntimeError("LLM_BASE_URL is required for LLM_PROVIDER=openai_compatible.")
        return OpenAICompatibleLLM(base, s.llm_api_key)
    raise RuntimeError("LLM_PROVIDER is not set (groq, openai_compatible or fake).")
