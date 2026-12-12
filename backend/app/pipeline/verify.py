"""Stage 8: zoom-in verification of low-confidence text (blueprint §5).

Crop each low-confidence text box with padding, upscale it and ask for an exact transcription.
Agree → raise confidence and mark verified. Disagree → keep both readings and flag them in `uncertain`.
"""

from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass, field

from PIL import Image

from app.core.config import get_settings
from app.pipeline.imaging import crop_box, encode
from app.prompts import load_prompt
from app.providers.base import ProviderError, VisionProvider
from app.schemas.context import ContextDoc, TextItem, Uncertain


@dataclass
class VerifyStats:
    checked: int = 0
    agreed: int = 0
    flagged: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    readings: list[dict] = field(default_factory=list)


def _norm(text: str) -> str:
    text = text.lower().replace("…", "").replace("...", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .,:;\"'“”‘’")


def candidates(doc: ContextDoc) -> list[TextItem]:
    s = get_settings()
    items: list[TextItem] = list(doc.text)
    if doc.payload.mode == "diagram":
        items += list(doc.payload.entities)
    low = [t for t in items if t.box_2d and t.confidence < s.verify_threshold and not t.verified]
    return sorted(low, key=lambda t: t.confidence)[: s.verify_cap]


async def verify(doc: ContextDoc, img: Image.Image, provider: VisionProvider, source: dict) -> VerifyStats:
    stats = VerifyStats()
    targets = candidates(doc)
    if not targets:
        return stats
    system = load_prompt("verify", "v1")

    async def reread(item: TextItem):
        crop = encode(crop_box(img, item.box_2d or [0, 0, 1000, 1000]), "PNG")
        try:
            return item, await provider.read_region(
                crop, system=system, context={**source, "ref_id": item.id, "first_reading": item.text}
            )
        except ProviderError:
            return item, None

    results = await asyncio.gather(*(reread(t) for t in targets))
    by_ref = {u.ref_id: u for u in doc.uncertain if u.ref_id}
    for item, res in results:
        stats.checked += 1
        if res is None or not res.parsed:
            continue
        stats.input_tokens += res.input_tokens
        stats.output_tokens += res.output_tokens
        second = str(res.parsed.get("text", "")).strip()
        second_conf = float(res.parsed.get("confidence", 0) or 0)
        stats.readings.append({"id": item.id, "first": item.text, "second": second})
        if (
            second
            and second.upper() != "UNREADABLE"
            and _norm(second) == _norm(item.text)
            and item.text != "UNREADABLE"
        ):
            item.verified = True
            item.confidence = round(max(item.confidence, min(0.95, max(second_conf, 0.8))), 3)
            stats.agreed += 1
            if item.id in by_ref and by_ref[item.id].resolution is None:
                doc.uncertain = [u for u in doc.uncertain if u.ref_id != item.id]
            continue
        stats.flagged += 1
        unreadable = not second or second.upper() == "UNREADABLE"
        note = (
            "A zoomed-in re-read could not confirm this text."
            if unreadable
            else "A zoomed-in re-read differs from the first reading."
        )
        existing = by_ref.get(item.id)
        if existing:
            existing.first_reading = item.text
            existing.re_read = None if unreadable else second
        else:
            u = Uncertain(
                ref_id=item.id, note=note, first_reading=item.text, re_read=None if unreadable else second
            )
            doc.uncertain.append(u)
            by_ref[item.id] = u
    return stats
