"""Gemini provider: native JSON-Schema structured output; boxes come back as box_2d in 0-1000."""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator

from google import genai
from google.genai import errors, types

from app.core.config import Settings
from app.providers.base import ProviderError, ProviderResult, as_json, image_mime, with_retries


def _wrap(exc: Exception) -> ProviderError:
    if isinstance(exc, asyncio.TimeoutError):
        return ProviderError("provider timed out", status=504, retryable=True)
    if isinstance(exc, errors.APIError):
        code = getattr(exc, "code", None) or 0
        if code == 429 and ("PerDay" in str(exc) or "per day" in str(exc)):
            # A daily quota resets in hours: retrying now only burns the job's attempts.
            return ProviderError(
                "daily quota exhausted",
                status=429,
                retryable=False,
                code="PROVIDER_QUOTA",
                user_message="The vision model's daily request quota is used up. "
                "Try again after it resets, or enable billing on the API key.",
            )
        return ProviderError(f"provider error {code}", status=code, retryable=code == 429 or code >= 500)
    return ProviderError(f"provider call failed: {type(exc).__name__}", retryable=False)


REGION_KINDS = ["text", "button", "input", "icon", "image", "chart", "diagram", "other"]
REGION_SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string"},
        "kind": {"type": "string", "enum": REGION_KINDS},
        "text": {"type": "string"},
        "answer": {"type": "string"},
        "confidence": {"type": "number"},
    },
    "required": ["label", "kind", "text", "answer", "confidence"],
}


class GeminiProvider:
    name = "gemini"

    def __init__(self, settings: Settings):
        self.s = settings
        self.client = genai.Client(api_key=settings.gemini_api_key)

    async def _generate(
        self, *, model: str, contents: list, system: str, schema: dict | None, temperature: float = 0.2
    ) -> ProviderResult:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json" if schema else "text/plain",
            response_json_schema=schema,
        )

        async def call() -> ProviderResult:
            started = time.perf_counter()
            try:
                resp = await asyncio.wait_for(
                    self.client.aio.models.generate_content(model=model, contents=contents, config=config),
                    timeout=self.s.provider_timeout_s,
                )
            except Exception as exc:  # noqa: BLE001 — mapped to retryable / non-retryable
                raise _wrap(exc) from exc
            text = resp.text or ""
            parsed = None
            if schema:
                try:
                    parsed = json.loads(text)
                except json.JSONDecodeError:
                    parsed = None  # stage 7 reports this and triggers the repair retry
            usage = resp.usage_metadata
            return ProviderResult(
                raw_text=text,
                parsed=parsed,
                model=model,
                input_tokens=(usage.prompt_token_count or 0) if usage else 0,
                output_tokens=((usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0))
                if usage
                else 0,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        return await with_retries(call)

    @staticmethod
    def _image(data: bytes) -> types.Part:
        return types.Part.from_bytes(data=data, mime_type=image_mime(data))

    async def classify(self, image: bytes, labels: list[str], *, system: str, schema: dict) -> ProviderResult:
        return await self._generate(
            model=self.s.router_model or self.s.vision_model,
            contents=[self._image(image), f"Allowed types: {', '.join(labels)}"],
            system=system,
            schema=schema,
            temperature=0,
        )

    async def extract(
        self, image: bytes, system: str, schema: dict, known_facts: dict, *, model: str | None = None
    ) -> ProviderResult:
        facts = "Known facts computed by code (use them, do not contradict them):\n" + as_json(known_facts)
        return await self._generate(
            model=model or self.s.vision_model,
            contents=[self._image(image), facts],
            system=system,
            schema=schema,
        )

    async def read_region(self, crop: bytes, *, system: str, context: dict | None = None) -> ProviderResult:
        schema = {
            "type": "object",
            "properties": {"text": {"type": "string"}, "confidence": {"type": "number"}},
            "required": ["text", "confidence"],
        }
        # The first reading is deliberately not sent: the re-read must be independent.
        return await self._generate(
            model=self.s.vision_model,
            contents=[self._image(crop)],
            system=system,
            schema=schema,
            temperature=0,
        )

    async def ask_region(self, crop: bytes, *, system: str, question: str, context: dict) -> ProviderResult:
        where = (
            f"The crop is the region {context.get('box_2d')} (y0, x0, y1, x1 on a 0-1000 grid) of an image "
            f"described as: {context.get('summary') or 'unknown'}"
        )
        return await self._generate(
            model=self.s.vision_model,
            contents=[self._image(crop), where, f"Question: {question or 'What is this?'}"],
            system=system,
            schema=REGION_SCHEMA,
            temperature=0,
        )

    async def complete_json(
        self, system: str, prompt: str, schema: dict, *, task: str, material: dict | None = None
    ) -> ProviderResult:
        return await self._generate(
            model=self.s.vision_model, contents=[prompt], system=system, schema=schema
        )

    async def complete_text(self, system: str, prompt: str) -> ProviderResult:
        return await self._generate(model=self.s.vision_model, contents=[prompt], system=system, schema=None)

    async def chat(
        self, image: bytes | None, context: dict, messages: list[dict], *, system: str
    ) -> AsyncIterator[str]:
        parts: list = []
        if image is not None:
            parts.append(self._image(image))
        parts.append("<context>\n" + as_json(context) + "\n</context>")
        contents = [
            types.Content(
                role="user", parts=[types.Part.from_text(text=p) if isinstance(p, str) else p for p in parts]
            )
        ]
        for m in messages:
            role = "model" if m["role"] == "assistant" else "user"
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m["content"])]))
        config = types.GenerateContentConfig(system_instruction=system, temperature=0.3)
        try:
            stream = await self.client.aio.models.generate_content_stream(
                model=self.s.vision_model, contents=contents, config=config
            )
            async for chunk in stream:
                if chunk.text:
                    yield chunk.text
        except Exception as exc:  # noqa: BLE001
            raise _wrap(exc) from exc

    async def embed(self, texts: list[str], *, query: bool = False) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), 64):
            batch = texts[i : i + 64]

            async def call(batch=batch):
                try:
                    resp = await self.client.aio.models.embed_content(
                        model=self.s.embedding_model,
                        contents=batch,
                        config=types.EmbedContentConfig(
                            task_type="RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT",
                            output_dimensionality=self.s.embedding_dim,
                        ),
                    )
                except Exception as exc:  # noqa: BLE001
                    raise _wrap(exc) from exc
                return [list(e.values or []) for e in resp.embeddings or []]

            out.extend(await with_retries(call))
        return out
