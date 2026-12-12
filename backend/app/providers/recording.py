"""Wraps a live provider and saves its answers as FakeProvider fixtures, so a live eval run becomes the
recorded responses CI replays (blueprint §16)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from app.pipeline.imaging import dhash, open_rgb
from app.providers.base import ProviderResult


class RecordingProvider:
    def __init__(self, inner, out_dir: str | Path, names: dict[str, str] | None = None):
        self.inner, self.name = inner, inner.name
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.names = names or {}  # sha256 → readable fixture name

    def _file(self, sha: str) -> Path:
        return self.out / f"{self.names.get(sha, sha[:16])}.json"

    def _update(self, image: bytes, fn) -> None:
        sha = hashlib.sha256(image).hexdigest()
        f = self._file(sha)
        record = (
            json.loads(f.read_text())
            if f.exists()
            else {"name": f.stem, "sha256": sha, "phash": dhash(open_rgb(image))}
        )
        fn(record)
        f.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")

    async def classify(self, image, labels, *, system, schema) -> ProviderResult:
        res = await self.inner.classify(image, labels, system=system, schema=schema)
        # the router sees a reduced image; key the route by the reduced image's own hash too
        self._update(image, lambda r: r.__setitem__("route", res.parsed))
        return res

    async def extract(self, image, system, schema, known_facts, *, model=None) -> ProviderResult:
        res = await self.inner.extract(image, system, schema, known_facts, model=model)
        if "section_path" not in known_facts and res.parsed:
            self._update(
                image,
                lambda r: r.setdefault("extract", {}).__setitem__(
                    known_facts.get("mode", "general"), res.parsed
                ),
            )
        return res

    async def read_region(self, crop, *, system, context=None) -> ProviderResult:
        res = await self.inner.read_region(crop, system=system, context=context)
        ctx = context or {}
        sha = ctx.get("source_sha256")
        if sha and res.parsed and ctx.get("ref_id"):
            f = self._file(sha)
            if f.exists():
                record = json.loads(f.read_text())
                record.setdefault("read_region", {})[ctx["ref_id"]] = res.parsed
                f.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")
        return res

    async def complete_text(self, system, prompt):
        return await self.inner.complete_text(system, prompt)

    def chat(self, image, context, messages, *, system):
        return self.inner.chat(image, context, messages, system=system)

    async def embed(self, texts, *, query=False):
        return await self.inner.embed(texts, query=query)
