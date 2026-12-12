"""One flat list of grounded elements from a ContextDoc — what the box overlay, search and chat share."""

from __future__ import annotations

from app.core.config import get_settings
from app.schemas.context import ContextDoc


def _iou(a: list[int] | None, b: list[int] | None) -> float:
    if not a or not b:
        return 0.0
    y1, x1, y2, x2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y2 - y1) * max(0, x2 - x1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def _inside(inner: list[int] | None, outer: list[int] | None) -> float:
    """Share of `inner`'s area that lies within `outer`."""
    if not inner or not outer:
        return 0.0
    y1, x1, y2, x2 = (
        max(inner[0], outer[0]),
        max(inner[1], outer[1]),
        min(inner[2], outer[2]),
        min(inner[3], outer[3]),
    )
    area = (inner[2] - inner[0]) * (inner[3] - inner[1])
    return max(0, y2 - y1) * max(0, x2 - x1) / area if area else 0.0


def elements(doc: ContextDoc) -> list[dict]:
    """[{id, kind, label, layer, box_2d, confidence, verified, section}] in id order.

    layer: components | text | unsure. "unsure" = flagged in `uncertain` and not yet resolved by the user.
    Text items that just repeat a component's label and sit inside it (a button's caption) are folded into
    the component, so the overlay doesn't draw the same thing twice.
    """
    unsure = {u.ref_id for u in doc.uncertain if u.ref_id and u.resolution in (None, "unreadable")}
    out: list[dict] = []
    p = doc.payload

    def add(item, kind: str, label: str, layer: str, section: str) -> None:
        out.append(
            {
                "id": item.id,
                "kind": kind,
                "label": label,
                "layer": "unsure" if item.id in unsure else layer,
                "box_2d": item.box_2d,
                "confidence": round(item.confidence, 3),
                "verified": item.verified,
                "section": section,
            }
        )

    comps: list = []
    if p.mode == "ui":
        for r in p.regions:
            add(r, "region", r.name, "components", "payload.regions")
        for c in p.components:
            add(c, c.kind, c.label or c.kind, "components", "payload.components")
            comps.append(c)
    elif p.mode == "diagram":
        for e in p.entities:
            add(e, "entity", e.text, "components", "payload.entities")
    elif p.mode == "document":
        for eq in p.equations:
            add(eq, "equation", eq.latex, "text", "payload.equations")
        for f in p.figures:
            add(f, "figure", f.label, "components", "payload.figures")
        for t in p.tables:
            add(t, "table", t.caption or f"Table ({len(t.rows)} rows)", "components", "payload.tables")
    elif p.mode == "chart":
        for s in p.series:
            add(s, "series", s.name, "components", "payload.series")
    else:
        for o in p.objects:
            add(o, "object", o.label, "components", "payload.objects")

    for t in doc.text:
        dup = any(
            (c.label or "").strip().lower() == t.text.strip().lower()
            and (_iou(c.box_2d, t.box_2d) > 0.5 or _inside(t.box_2d, c.box_2d) > 0.8)
            for c in comps
        )
        if not dup:
            add(t, t.role, t.text, "text", "text")

    def key(e: dict) -> tuple[int, str]:
        tail = e["id"].split("_")[-1]
        return (int(tail) if tail.isdigit() else 10**9, e["id"])

    return sorted(out, key=key)


def is_low_confidence(confidence: float) -> bool:
    return confidence < get_settings().verify_threshold
