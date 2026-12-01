"""The one wrapper every LLM call goes through.

- renders a versioned template from /prompts,
- asks the hub's arbiter (or any OpenAI-compatible server in standalone mode) for
  JSON constrained by a Pydantic schema,
- validates, and retries with the validation error,
- backs off on 503/502/connection errors (the hub may be busy, swapping, or off),
- logs every attempt (prompt, raw output, parsed output, model, sampling, timing,
  accepted) to the ``llm_calls`` table.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..config import LLMSettings
from .prompts import PromptLibrary

log = logging.getLogger("show.llm")
T = TypeVar("T", bound=BaseModel)


class LLMUnavailable(Exception):
    """The model server can't be reached right now (hub off, busy or swapping)."""


class LLMInvalid(Exception):
    """The model kept returning output that does not validate."""


class LLMStats:
    def __init__(self) -> None:
        self.calls = 0
        self.failures = 0
        self.tokens_out = 0
        self.gen_seconds = 0.0
        self.last_tok_s: float | None = None

    def as_dict(self) -> dict:
        return {"calls": self.calls, "failures": self.failures, "tokens_out": self.tokens_out,
                "tok_s": round(self.tokens_out / self.gen_seconds, 1) if self.gen_seconds else None,
                "last_tok_s": self.last_tok_s}


def _strip_fences(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    return m.group(1).strip() if m else text


class LLMClient:
    def __init__(self, settings: LLMSettings, store=None, prompts: PromptLibrary | None = None,
                 transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.s = settings
        self.store = store
        self.prompts = prompts or PromptLibrary()
        self.stats = LLMStats()
        headers = {"X-Client": settings.client_name}
        if settings.api_key:
            headers["Authorization"] = f"Bearer {settings.api_key}"
        self.http = httpx.AsyncClient(base_url=settings.endpoint.rstrip("/"), headers=headers,
                                      timeout=httpx.Timeout(settings.timeout_s, connect=5.0),
                                      transport=transport)
        self.arbiter_version: str | None = None

    async def aclose(self) -> None:
        await self.http.aclose()

    async def ping(self) -> dict:
        """Check the endpoint; returns models and the arbiter API version if present."""
        r = await self.http.get("/models", timeout=5.0)
        r.raise_for_status()
        self.arbiter_version = r.headers.get("x-arbiter-version")
        return {"models": [m["id"] for m in r.json().get("data", [])],
                "arbiter_version": self.arbiter_version}

    async def structured(self, template: str, variables: dict, schema: type[T], *,
                         priority: str = "background", purpose: str | None = None,
                         temperature: float | None = None, max_tokens: int = 1500,
                         stop_event: asyncio.Event | None = None) -> T:
        tpl = self.prompts.get(template)
        system, user = tpl.render(variables)
        if self.s.disable_thinking:
            system = (system + "\n/no_think").strip()
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        json_schema = schema.model_json_schema()
        sampling = {"temperature": self.s.temperature if temperature is None else temperature,
                    "max_tokens": max_tokens}
        last_error = ""
        for attempt in range(1, self.s.max_retries + 2):
            body = {
                "model": self.s.model,
                "messages": messages,
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": schema.__name__, "schema": json_schema}},
                **sampling,
            }
            if self.s.disable_thinking:
                body["reasoning_effort"] = "none"
            body["seed"] = random.randint(1, 2**31 - 1)  # retries must not repeat the same output
            t0 = time.monotonic()
            data = await self._post(body, priority, stop_event)
            ms = int((time.monotonic() - t0) * 1000)
            raw = data["choices"][0]["message"].get("content") or ""
            usage = data.get("usage") or {}
            self.stats.calls += 1
            if usage.get("completion_tokens"):
                self.stats.tokens_out += usage["completion_tokens"]
                self.stats.gen_seconds += ms / 1000
                self.stats.last_tok_s = round(usage["completion_tokens"] / max(ms / 1000, 1e-3), 1)
            parsed = None
            try:
                obj = json.loads(_strip_fences(raw))
                parsed = schema.model_validate(obj)
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = str(exc)[:1500]
            self._log(purpose or template, tpl, priority, sampling, messages, raw,
                      parsed.model_dump() if parsed else None, ms, attempt, parsed is not None,
                      None if parsed else last_error)
            if parsed is not None:
                return parsed
            self.stats.failures += 1
            # Retry fresh (not by continuing the broken output) with a note about the error;
            # truncated JSON usually means a field ran long.
            hint = ("Your previous answer was cut off or malformed. Keep every text field short."
                    if "Unterminated" in last_error or "Expecting" in last_error else
                    "Your previous answer did not match the schema: " + last_error[:600])
            messages = [messages[0], {"role": "user", "content": user + "\n\nNOTE: " + hint}]
            sampling["temperature"] = max(0.3, sampling["temperature"] - 0.2)
        raise LLMInvalid(f"{template}: no valid output after {self.s.max_retries + 1} tries: {last_error}")

    async def _post(self, body: dict, priority: str, stop_event: asyncio.Event | None) -> dict:
        delay = 2.0
        waited = 0.0
        while True:
            if stop_event is not None and stop_event.is_set():
                raise LLMUnavailable("stopping")
            try:
                r = await self.http.post("/chat/completions", json=body,
                                         headers={"X-Priority": priority})
                if r.status_code in (502, 503, 504, 429):
                    raise LLMUnavailable(f"HTTP {r.status_code}: {r.text[:200]}")
                if r.status_code == 409:  # swap blocked by the hub's policy
                    raise LLMUnavailable("model swap blocked by the hub")
                r.raise_for_status()
                self.arbiter_version = r.headers.get("x-arbiter-version", self.arbiter_version)
                return r.json()
            except (httpx.TransportError, LLMUnavailable) as exc:
                if waited >= self.s.max_backoff_s:
                    raise LLMUnavailable(str(exc)) from exc
                log.info("LLM unavailable (%s); retrying in %.0fs", exc, delay)
                await asyncio.sleep(delay)
                waited += delay
                delay = min(delay * 2, 20.0)

    def _log(self, purpose, tpl, priority, sampling, messages, raw, parsed, ms, attempt, ok, err):
        if self.store is None:
            return
        try:
            self.store.log_llm_call(purpose=purpose, template=tpl.name, template_version=tpl.version,
                                    priority=priority, model=self.s.model, sampling=sampling,
                                    prompt=messages, raw_output=raw, parsed=parsed, duration_ms=ms,
                                    attempt=attempt, accepted=int(ok), error=err)
        except Exception:
            log.exception("could not log LLM call")


class MockLLM:
    """Deterministic stand-in for tests and offline development.

    ``responder(template, variables, schema)`` returns a dict (validated against the
    schema) or a model instance.
    """

    def __init__(self, responder, store=None) -> None:
        self.responder = responder
        self.store = store
        self.stats = LLMStats()
        self.calls: list[tuple[str, dict]] = []
        self.arbiter_version = "1.0.0"

    async def ping(self) -> dict:
        return {"models": ["mock"], "arbiter_version": "1.0.0"}

    async def structured(self, template, variables, schema, **kw):
        self.calls.append((template, variables))
        self.stats.calls += 1
        out = self.responder(template, variables, schema)
        return out if isinstance(out, BaseModel) else schema.model_validate(out)

    async def aclose(self) -> None:
        return None
