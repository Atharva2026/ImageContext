"""Split a context into search chunks: summary, each element, structure, explanation, tags (blueprint §10)."""

from __future__ import annotations

from app.pipeline.elements import elements
from app.pipeline.render import plain_title, render_block
from app.schemas.context import ContextDoc


def chunks(doc: ContextDoc, overrides: dict[str, str]) -> list[dict]:
    out = [
        {
            "section": "summary",
            "element_id": None,
            "label": plain_title(doc.title),
            "kind": doc.payload.mode,
            "box_2d": None,
            "content": f"{plain_title(doc.title)}. {overrides.get('summary', doc.summary)} ({doc.image_type})",
        }
    ]
    for e in elements(doc):
        out.append(
            {
                "section": e["section"],
                "element_id": e["id"],
                "label": e["label"],
                "kind": e["kind"],
                "box_2d": e["box_2d"],
                "content": f"{e['label']} ({e['kind']})",
            }
        )
    structure = overrides.get("payload", render_block(doc, "payload"))
    if structure.strip():
        out.append(
            {
                "section": "payload",
                "element_id": None,
                "label": "Structure",
                "kind": "section",
                "box_2d": None,
                "content": structure[:4000],
            }
        )
    explanation = getattr(doc.payload, "explanation", None)
    if explanation:
        out.append(
            {
                "section": "payload.explanation",
                "element_id": None,
                "label": "Explanation",
                "kind": "section",
                "box_2d": None,
                "content": explanation[:4000],
            }
        )
    tags = overrides.get("tags") or " ".join(doc.tags)
    if tags.strip():
        out.append(
            {
                "section": "tags",
                "element_id": None,
                "label": "Tags",
                "kind": "section",
                "box_2d": None,
                "content": tags,
            }
        )
    if overrides.get("notes"):
        out.append(
            {
                "section": "notes",
                "element_id": None,
                "label": "Notes",
                "kind": "section",
                "box_2d": None,
                "content": overrides["notes"][:4000],
            }
        )
    return out
