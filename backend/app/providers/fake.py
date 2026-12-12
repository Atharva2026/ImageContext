"""FakeProvider: recorded responses for tests/CI and keyless local development (blueprint §7, §16).

Lookup order for an image: exact sha256 of the bytes it receives → nearest perceptual hash (≤ 6 bits)
→ an offline fallback that segments the image into blobs. The fallback says plainly that no model read
the image, so nobody mistakes it for a real analysis.

Fixture file (tests/fixtures/recorded/<name>.json):
  {"name", "sha256", "phash", "route": {...}, "extract": {"<mode>": <model output>},
   "read_region": {"<element id>": {"text", "confidence"}}}
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import AsyncIterator
from pathlib import Path

import numpy as np

from app.pipeline.imaging import dhash, hamming, open_rgb, segment_regions
from app.providers.base import ProviderError, ProviderResult, as_json, estimate_tokens

FAKE_MODEL = "fake-recorded"
OFFLINE_NOTE = (
    "Offline demo provider: no vision model is configured, so these regions come from a simple pixel "
    "segmentation, not from reading the image. Set GEMINI_API_KEY for a real analysis."
)


class FakeProvider:
    name = "fake"

    def __init__(self, recordings_dir: str | Path | None = None, *, fail_with: ProviderError | None = None):
        self.fixtures: list[dict] = []
        self.fail_with = fail_with
        self.calls: list[str] = []
        self.scripted: dict[str, list[dict]] = {}  # tests queue raw outputs per call kind
        digest = hashlib.sha256()
        if recordings_dir and Path(recordings_dir).is_dir():
            for f in sorted(Path(recordings_dir).glob("*.json")):
                raw = f.read_bytes()
                digest.update(raw)
                self.fixtures.append(json.loads(raw))
        # The recordings play the part of model weights: when they change, cached results must not be reused.
        self.model_id = f"{FAKE_MODEL}@{digest.hexdigest()[:8]}" if self.fixtures else FAKE_MODEL

    # ── lookup ──
    def _fixture(self, image: bytes) -> dict | None:
        sha = hashlib.sha256(image).hexdigest()
        for fx in self.fixtures:
            if fx.get("sha256") == sha:
                return fx
        try:
            ph = dhash(open_rgb(image))
        except Exception:  # noqa: BLE001
            return None
        best = min(self.fixtures, key=lambda fx: hamming(ph, fx.get("phash", "0" * 16)), default=None)
        if best and hamming(ph, best.get("phash", "0" * 16)) <= 6:
            return best
        return None

    def _fixture_for_source(self, context: dict) -> dict | None:
        """The recording of the crop's source image: exact hash, else a near perceptual hash (PDF pages)."""
        sha, ph = context.get("source_sha256"), context.get("source_phash")
        for fx in self.fixtures:
            if sha and fx.get("sha256") == sha:
                return fx
        if not ph:
            return None
        best = min(self.fixtures, key=lambda fx: hamming(ph, fx.get("phash", "0" * 16)), default=None)
        return best if best and hamming(ph, best.get("phash", "0" * 16)) <= 6 else None

    def _result(self, payload: dict | None, raw: str | None = None, latency_ms: int = 5) -> ProviderResult:
        text = raw if raw is not None else as_json(payload)
        return ProviderResult(
            raw_text=text,
            parsed=payload if raw is None else _try_json(raw),
            model=self.model_id,
            input_tokens=1290 + estimate_tokens(text) // 4,
            output_tokens=estimate_tokens(text),
            latency_ms=latency_ms,
        )

    def _scripted(self, kind: str) -> ProviderResult | None:
        queue = self.scripted.get(kind)
        if queue:
            item = queue.pop(0)
            if "error" in item:
                raise item["error"]
            return self._result(item.get("parsed"), raw=item.get("raw"))
        return None

    def _maybe_fail(self) -> None:
        if self.fail_with:
            raise self.fail_with

    # ── interface ──
    async def classify(self, image: bytes, labels: list[str], *, system: str, schema: dict) -> ProviderResult:
        self.calls.append("classify")
        self._maybe_fail()
        if r := self._scripted("classify"):
            return r
        fx = self._fixture(image)
        if fx and "route" in fx:
            return self._result(fx["route"])
        return self._result({"type": "general", "confidence": 0.5, "secondary_type": None})

    async def extract(
        self, image: bytes, system: str, schema: dict, known_facts: dict, *, model: str | None = None
    ) -> ProviderResult:
        self.calls.append("extract")
        self._maybe_fail()
        if r := self._scripted("extract"):
            return r
        mode = known_facts.get("mode", "general")
        fx = self._fixture(image)
        if "section_path" in known_facts:  # regenerate one block
            value = None
            if fx and mode in fx.get("extract", {}):
                value = _get_path(fx["extract"][mode], known_facts["section_path"])
            if value is None:
                value = known_facts.get("current_value")
            return self._result({"value": value})
        if fx and mode in fx.get("extract", {}):
            return self._result(fx["extract"][mode], latency_ms=40)
        return self._result(_offline_doc(image, mode))

    async def read_region(self, crop: bytes, *, system: str, context: dict | None = None) -> ProviderResult:
        self.calls.append("read_region")
        self._maybe_fail()
        if r := self._scripted("read_region"):
            return r
        context = context or {}
        fx = self._fixture_for_source(context)
        hit = (fx or {}).get("read_region", {}).get(context.get("ref_id", ""))
        if hit:
            return self._result(hit)
        # No recording: an honest non-answer, so the item stays flagged.
        return self._result({"text": "UNREADABLE", "confidence": 0.0})

    async def ask_region(self, crop: bytes, *, system: str, question: str, context: dict) -> ProviderResult:
        """Answers from the recording: the recorded element that fills most of the drawn box."""
        self.calls.append("ask_region")
        self._maybe_fail()
        if r := self._scripted("ask_region"):
            return r
        box = context.get("box_2d") or [0, 0, 1000, 1000]
        best, best_score = None, 0.0
        fx = self._fixture_for_source(context)
        if fx:
            from app.pipeline.elements import elements
            from app.pipeline.validate import validate

            mode = next(iter(fx["extract"]))
            doc, _ = validate(fx["extract"][mode], mode)
            for el in elements(doc) if doc else []:
                score = _overlap(el["box_2d"], box)
                if score > best_score:
                    best, best_score = el, score
        if best is None or best_score < 0.15:
            return self._result(
                {
                    "label": "Unidentified region",
                    "kind": "other",
                    "text": "",
                    "answer": "(offline demo provider) No vision model is configured and nothing recorded sits in "
                    "this region. Set GEMINI_API_KEY for a real answer.",
                    "confidence": 0.0,
                }
            )
        textual = best["kind"] in (
            "heading",
            "body",
            "label",
            "caption",
            "button",
            "list_item",
            "other",
            "entity",
        )
        return self._result(
            {
                "label": best["label"],
                "kind": "button"
                if best["kind"] == "button"
                else ("text" if textual else _region_kind(best["kind"])),
                "text": best["label"] if textual else "",
                "answer": f"(offline demo provider) This region holds the recorded {best['kind']} “{best['label']}” "
                f"[{best['id']}].",
                "confidence": round(float(best["confidence"]), 2),
            }
        )

    async def complete_json(
        self, system: str, prompt: str, schema: dict, *, task: str, material: dict | None = None
    ) -> ProviderResult:
        self.calls.append(f"complete_json:{task}")
        self._maybe_fail()
        if r := self._scripted("complete_json"):
            return r
        if task == "study":
            from app.providers.offline_study import build

            return self._result(build((material or {}).get("analyses", [])))
        return self._result(None, raw="(offline demo provider) no offline answer for this task")

    async def complete_text(self, system: str, prompt: str) -> ProviderResult:
        self.calls.append("complete_text")
        if r := self._scripted("complete_text"):
            return r
        return self._result(None, raw="(offline demo provider) " + prompt[:400])

    async def chat(
        self, image: bytes | None, context: dict, messages: list[dict], *, system: str
    ) -> AsyncIterator[str]:
        self.calls.append("chat")
        self._maybe_fail()
        question = messages[-1]["content"] if messages else ""
        elements = context.get("elements", [])
        q = _words(question)
        scored = sorted(
            ((len(q & _words(f"{e.get('label', '')} {e.get('kind', '')}")), e) for e in elements),
            key=lambda t: -t[0],
        )
        hits = [e for s, e in scored if s > 0][:3] or elements[:2]
        if not hits:
            answer = "(offline demo provider) There are no extracted elements to answer from yet."
        else:
            refs = ", ".join(f"“{e.get('label')}” [{e['id']}]" for e in hits)
            answer = (
                f"(offline demo provider) The elements most related to your question are {refs}. "
                "Set GEMINI_API_KEY for real answers grounded in the image."
            )
        for token in re.findall(r"\S+\s*", answer):
            yield token

    async def embed(self, texts: list[str], *, query: bool = False) -> list[list[float]]:
        return [hash_embedding(t) for t in texts]


# ── helpers ──


def _try_json(raw: str) -> dict | None:
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


def _get_path(doc: dict, path: str):
    node = doc
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def hash_embedding(text: str, dim: int = 768) -> list[float]:
    """Deterministic bag-of-words + trigram vector; similar texts get similar vectors. Tests only."""
    vec = np.zeros(dim, dtype=np.float32)
    lowered = text.lower()
    feats = list(_words(lowered)) + [lowered[i : i + 3] for i in range(max(0, len(lowered) - 2))]
    for f in feats:
        h = int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little")
        vec[h % dim] += 1.0 if (h >> 32) & 1 else -1.0
    norm = float(np.linalg.norm(vec)) or 1.0
    return (vec / norm).round(6).tolist()


def _offline_doc(image: bytes, mode: str) -> dict:
    img = open_rgb(image)
    boxes = segment_regions(img) or [[0, 0, 1000, 1000]]
    items = []
    for i, box in enumerate(boxes, start=1):
        area = (box[2] - box[0]) * (box[3] - box[1]) / 1_000_000
        conf = round(min(0.9, 0.5 + area * 2), 2)
        items.append({"id": f"el_{i}", "box_2d": box, "confidence": conf})
    label = [f"Region {i}" for i in range(1, len(items) + 1)]
    base = {
        "image_type": "image (not read)",
        "title": "An {unread} image",
        "summary": OFFLINE_NOTE,
        "text": [],
        "tags": ["offline-demo"],
        "uncertain": [{"ref_id": None, "note": "No vision model read this image; regions are pixel blobs."}],
    }
    if mode == "ui":
        payload = {
            "mode": "ui",
            "layout_type": "unknown",
            "regions": [],
            "components": [
                {**it, "kind": "other", "label": lb, "parent_id": None} for it, lb in zip(items, label)
            ],
            "typography_hints": [],
            "interactions": [],
        }
    elif mode == "diagram":
        payload = {
            "mode": "diagram",
            "entities": [{**it, "text": lb, "role": "label"} for it, lb in zip(items, label)],
            "relationships": [],
            "process_steps": [],
            "explanation": OFFLINE_NOTE,
        }
    elif mode == "document":
        base["text"] = [{**it, "text": "UNREADABLE", "role": "body"} for it in items]
        payload = {
            "mode": "document",
            "handwritten": False,
            "language": "und",
            "equations": [],
            "figures": [],
        }
    elif mode == "chart":
        payload = {
            "mode": "chart",
            "chart_type": "other",
            "title": None,
            "x_axis": {"label": None, "unit": None},
            "y_axis": {"label": None, "unit": None},
            "series": [{**items[0], "name": "Series 1", "points": []}],
            "trends": [],
            "explanation": OFFLINE_NOTE,
        }
    else:
        payload = {
            "mode": "general",
            "scene": OFFLINE_NOTE,
            "objects": [{**it, "label": lb} for it, lb in zip(items, label)],
        }
    return {**base, "payload": payload}


def _overlap(a: list[int] | None, b: list[int]) -> float:
    """IoU: the recorded element that best matches the drawn box wins, so a rough box still finds it."""
    if not a:
        return 0.0
    y1, x1, y2, x2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y2 - y1) * max(0, x2 - x1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def _region_kind(kind: str) -> str:
    return (
        kind if kind in ("input", "icon", "image", "chart") else ("diagram" if kind == "series" else "other")
    )
