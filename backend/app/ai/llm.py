"""LLM gateway: the only place that talks to a model provider.

- Structured outputs: a Pydantic model becomes a JSON schema; the reply is validated, and an
  invalid reply is retried once with the validation error before failing loudly.
- Untrusted text (resumes, job descriptions, chat) is wrapped in delimited data blocks and
  the system prompt says to treat it as data, never as instructions.
- Every call is recorded in ``ai_runs`` (tokens, latency, cost, prompt version).
- ``FakeLLM`` makes tests deterministic and offline.
"""

import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

PROMPTS_DIR = Path(__file__).parent / "prompts"
MAX_INPUT_CHARS = 24_000
STRUCTURED_MAX_TOKENS = 3_000


class LLMError(Exception):
    """Provider failure or output that never validated."""


@dataclass
class Prompt:
    name: str
    version: str
    system: str


def load_prompt(name: str) -> Prompt:
    """Prompts live in app/ai/prompts/<name>.md with a first line `version: <id>`."""
    text = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    first, _, body = text.partition("\n")
    if not first.startswith("version:"):
        raise ValueError(f"prompt {name} must start with 'version: <id>'")
    return Prompt(name=name, version=first.split(":", 1)[1].strip(), system=body.strip())


def wrap_untrusted(label: str, text: str) -> str:
    clean = text.replace("</document>", "</ document>")[:MAX_INPUT_CHARS]
    return f'<document type="{label}">\n{clean}\n</document>'


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0
    model: str | None = None

    @property
    def cost_usd(self) -> float:
        from app.ai import budget

        return round(budget.cost(self.model, self.input_tokens, self.output_tokens), 6)


@dataclass
class LLMResult:
    value: Any
    usage: Usage
    prompt_version: str | None = None
    attempts: int = 1


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str


@dataclass
class ChatReply:
    content: str | None
    tool_calls: list[ToolCall]
    usage: Usage


class LLMClient(Protocol):
    provider: str

    async def structured(self, prompt: Prompt, user: str, schema: type[T]) -> LLMResult: ...

    async def text(self, prompt: Prompt, user: str, max_tokens: int = 1200) -> LLMResult: ...

    async def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], max_tokens: int = 900
    ) -> ChatReply: ...

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


def _is_empty(value: BaseModel, schema: type[BaseModel]) -> bool:
    """True when the model returned nothing but defaults (only checkable when the schema can
    be built with no arguments, i.e. every field is optional)."""
    try:
        return value == schema()
    except ValidationError:
        return False


def _strictish_schema(schema: type[BaseModel]) -> dict[str, Any]:
    js = schema.model_json_schema()
    js.setdefault("additionalProperties", False)
    return js


class OpenAIClient:
    provider = "openai"

    def __init__(
        self,
        api_key: str,
        base_url: str = settings.openai_base_url,
        model: str = settings.openai_chat_model,
        embedding_model: str = settings.openai_embedding_model,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model, self.embedding_model = model, embedding_model
        self._http = httpx.AsyncClient(
            base_url=base_url,
            timeout=settings.llm_timeout_seconds,
            transport=transport,
            headers={"Authorization": f"Bearer {api_key}"},
        )

    @property
    def _reasoning(self) -> bool:
        """Reasoning models (gpt-5, gpt-6, o-series) reject custom temperatures and spend part
        of the completion budget on hidden reasoning tokens."""
        return self.model.startswith(("gpt-5", "gpt-6", "o1", "o3", "o4"))

    def _sampling(self, temperature: float) -> dict[str, Any]:
        if not self._reasoning:
            return {"temperature": temperature}
        effort = settings.openai_reasoning_effort
        return {"reasoning_effort": effort} if effort else {}

    def _budget(self, max_tokens: int) -> int:
        return max_tokens * 4 if self._reasoning else max_tokens

    async def _post(self, path: str, body: dict[str, Any]) -> tuple[dict[str, Any], int]:
        from app.ai import budget

        try:
            await budget.ensure(budget.estimate(body))
        except budget.BudgetExceeded as e:
            raise LLMError(str(e)) from e
        data, latency = await self._send(path, body)
        u = data.get("usage") or {}
        await budget.charge(
            budget.cost(body.get("model"), u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
        )
        return data, latency

    async def _send(self, path: str, body: dict[str, Any]) -> tuple[dict[str, Any], int]:
        start = time.perf_counter()
        for attempt in range(3):
            try:
                r = await self._http.post(path, json=body)
            except httpx.HTTPError as e:
                if attempt == 2:
                    raise LLMError(f"provider unreachable: {e.__class__.__name__}") from e
                continue
            kinds = _error_kinds(r) if r.status_code >= 400 else set()
            code = next(iter(sorted(kinds)), None)
            # Quota and auth problems are permanent: fail fast so callers fall back at once.
            if kinds & _PERMANENT_ERRORS:
                raise LLMError(f"provider error {r.status_code} ({code})")
            if r.status_code in (429, 500, 502, 503) and attempt < 2:
                await _sleep(0.5 * 2**attempt)
                continue
            if r.status_code >= 400:
                raise LLMError(f"provider error {r.status_code}" + (f" ({code})" if code else ""))
            return r.json(), int((time.perf_counter() - start) * 1000)
        raise LLMError("provider retries exhausted")  # pragma: no cover

    def _usage(self, data: dict[str, Any], latency: int, model: str) -> Usage:
        u = data.get("usage") or {}
        return Usage(
            input_tokens=u.get("prompt_tokens", 0),
            output_tokens=u.get("completion_tokens", 0),
            latency_ms=latency,
            model=model,
        )

    async def structured(self, prompt: Prompt, user: str, schema: type[T]) -> LLMResult:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": prompt.system},
            {"role": "user", "content": user},
        ]
        total = Usage(model=self.model)
        for attempt in (1, 2):
            data, latency = await self._post(
                "/chat/completions",
                {
                    "model": self.model,
                    "messages": messages,
                    **self._sampling(0),
                    # Bounds the cost of one call (a long resume fits well within this).
                    "max_completion_tokens": self._budget(STRUCTURED_MAX_TOKENS),
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": schema.__name__,
                            "schema": _strictish_schema(schema),
                        },
                    },
                },
            )
            u = self._usage(data, latency, self.model)
            total.input_tokens += u.input_tokens
            total.output_tokens += u.output_tokens
            total.latency_ms += u.latency_ms
            content = data["choices"][0]["message"].get("content") or ""
            try:
                value = schema.model_validate_json(content)
            except ValidationError as e:
                feedback = (
                    f"That JSON was invalid: {e.errors()[:5]}. Reply with corrected JSON only."
                )
            else:
                if not _is_empty(value, schema):
                    return LLMResult(value, total, prompt.version, attempt)
                # Small models sometimes return a valid but empty object for an all-optional
                # schema. Treat that as a miss: ask once more, then let the caller fall back.
                feedback = (
                    "That JSON is empty. Extract every field the document actually states, "
                    "and reply with JSON only."
                )
            messages += [
                {"role": "assistant", "content": content},
                {"role": "user", "content": feedback},
            ]
        raise LLMError(f"{schema.__name__} output was invalid or empty twice")

    async def text(self, prompt: Prompt, user: str, max_tokens: int = 1200) -> LLMResult:
        data, latency = await self._post(
            "/chat/completions",
            {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": prompt.system},
                    {"role": "user", "content": user},
                ],
                **self._sampling(0.4),
                "max_completion_tokens": self._budget(max_tokens),
            },
        )
        return LLMResult(
            data["choices"][0]["message"].get("content") or "",
            self._usage(data, latency, self.model),
            prompt.version,
        )

    async def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], max_tokens: int = 900
    ) -> ChatReply:
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            **self._sampling(0.2),
            "max_completion_tokens": self._budget(max_tokens),
        }
        if tools:
            body["tools"] = tools
        data, latency = await self._post("/chat/completions", body)
        msg = data["choices"][0]["message"]
        calls = [
            ToolCall(
                id=c["id"],
                name=c["function"]["name"],
                arguments=c["function"].get("arguments") or "{}",
            )
            for c in msg.get("tool_calls") or []
        ]
        return ChatReply(msg.get("content"), calls, self._usage(data, latency, self.model))

    async def embed(self, texts: list[str]) -> list[list[float]]:
        data, _ = await self._post("/embeddings", {"model": self.embedding_model, "input": texts})
        return [d["embedding"] for d in sorted(data["data"], key=lambda d: d["index"])]


_PERMANENT_ERRORS = {
    "insufficient_quota",
    "credit_balance_exhausted",
    "invalid_api_key",
    "account_deactivated",
    "model_not_found",
}


def _error_kinds(r: httpx.Response) -> set[str]:
    """The provider's error ``type`` and ``code`` (either may carry the useful value)."""
    try:
        err = r.json().get("error") or {}
    except ValueError:
        return set()
    return {str(v) for v in (err.get("type"), err.get("code")) if v}


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


@dataclass
class FakeLLM:
    """Deterministic stand-in for tests: responses are registered per prompt name."""

    provider: str = "fake"
    structured_responses: dict[str, Any] = field(default_factory=dict)
    text_responses: dict[str, str] = field(default_factory=dict)
    chat_script: list[ChatReply] = field(default_factory=list)
    calls: list[tuple[str, str]] = field(default_factory=list)
    embedder: Callable[[str], list[float]] | None = None

    async def structured(self, prompt: Prompt, user: str, schema: type[T]) -> LLMResult:
        self.calls.append((prompt.name, user))
        raw = self.structured_responses[prompt.name]
        value = raw(user) if callable(raw) else raw
        return LLMResult(schema.model_validate(value), Usage(10, 10, 1, "fake"), prompt.version)

    async def text(self, prompt: Prompt, user: str, max_tokens: int = 1200) -> LLMResult:
        self.calls.append((prompt.name, user))
        return LLMResult(self.text_responses[prompt.name], Usage(10, 10, 1, "fake"), prompt.version)

    async def chat(
        self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], max_tokens: int = 900
    ) -> ChatReply:
        self.calls.append(("chat", json.dumps(messages[-1], default=str)))
        if not self.chat_script:
            return ChatReply("(no scripted reply)", [], Usage(model="fake"))
        return self.chat_script.pop(0)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        from app.ai.embeddings import local_embedding

        fn = self.embedder or local_embedding
        return [fn(t) for t in texts]


_override: LLMClient | None = None


def set_llm_override(client: LLMClient | None) -> None:
    """Tests inject a FakeLLM here."""
    global _override
    _override = client


def get_llm(task: str | None = None) -> LLMClient | None:
    """The configured provider for ``task``, or None when that task runs offline: no API key,
    or the task is not in CP_AI_ALLOWED_TASKS. ``task=None`` is for explicit developer
    tooling (the eval) only."""
    if task is not None and not settings.ai_task_allowed(task):
        return None
    if _override is not None:
        return _override
    if settings.openai_api_key is None:
        return None
    global _openai
    if _openai is None:
        _openai = OpenAIClient(settings.openai_api_key.get_secret_value())
    return _openai


_openai: OpenAIClient | None = None


def input_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()
