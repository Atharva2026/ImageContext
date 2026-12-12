"""Compare two analyses ("what changed between v1 and v2?"). Grounded in the elements, not a model's guess:
elements are paired by label, then by position, and every difference points at a box on one image or both."""

from __future__ import annotations

import re

from app.core.errors import AppError
from app.pipeline.elements import _iou, elements
from app.pipeline.render import plain_title
from app.services.analyses import _load_current, view

MOVE = 25  # centre shift, on the 0-1000 grid, that counts as "moved"
RESIZE = 0.3  # relative area change that counts as "resized"
SAME_PLACE = 0.5  # IoU above which two differently labelled elements are the same thing, relabelled


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s$€£%.,:/→-]", "", s.lower())).strip()


def _centre(b: list[int]) -> tuple[float, float]:
    return ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)


def _anchors(b: list[int]) -> list[tuple[float, float]]:
    return [(b[0], b[1]), (b[0], b[3]), (b[2], b[1]), (b[2], b[3]), _centre(b)]


def _area(b: list[int]) -> float:
    return max(1, (b[2] - b[0]) * (b[3] - b[1]))


def _changes(a: dict, b: dict) -> list[str]:
    out = []
    if _norm(a["label"]) != _norm(b["label"]):
        out.append("text")
    if a["box_2d"] and b["box_2d"]:
        # Moved only if no corner (and not the centre) stayed put: a button that grew from its left edge
        # was resized, not moved.
        if all(
            max(abs(p[0] - q[0]), abs(p[1] - q[1])) > MOVE
            for p, q in zip(_anchors(a["box_2d"]), _anchors(b["box_2d"]))
        ):
            out.append("moved")
        if abs(_area(b["box_2d"]) / _area(a["box_2d"]) - 1) > RESIZE:
            out.append("resized")
    if a["kind"] != b["kind"]:
        out.append("kind")
    return out


def diff_elements(before: list[dict], after: list[dict]) -> dict:
    """Pair elements: same label (nearest box wins), then same place with a new label. The rest were
    added or removed. Regions are left out: they are layout, not content."""
    before = [e for e in before if e["kind"] != "region"]
    after = [e for e in after if e["kind"] != "region"]
    left = set(range(len(before)))
    pairs: list[tuple[dict, dict]] = []
    unpaired_after: list[dict] = []

    for b in after:
        same = [
            i
            for i in left
            if _norm(before[i]["label"]) == _norm(b["label"]) and before[i]["layer"] == b["layer"]
        ]
        if same:
            i = max(same, key=lambda i: _iou(before[i]["box_2d"], b["box_2d"]) - 0.001 * i)
            left.discard(i)
            pairs.append((before[i], b))
        else:
            unpaired_after.append(b)

    added = []
    for b in unpaired_after:
        near = [
            i
            for i in left
            if before[i]["kind"] == b["kind"] and _iou(before[i]["box_2d"], b["box_2d"]) > SAME_PLACE
        ]
        if near:
            i = max(near, key=lambda i: _iou(before[i]["box_2d"], b["box_2d"]))
            left.discard(i)
            pairs.append((before[i], b))
        else:
            added.append(b)

    removed = [before[i] for i in sorted(left)]
    changed, unchanged = [], 0
    for a, b in pairs:
        ch = _changes(a, b)
        if ch:
            changed.append({"before": a, "after": b, "changes": ch})
        else:
            unchanged += 1
    return {"added": added, "removed": removed, "changed": changed, "unchanged": unchanged}


def _sentences(d: dict, palette: dict) -> list[str]:
    def q(e: dict) -> str:
        return f"“{e['label']}”"

    out: list[str] = []
    for c in d["changed"]:
        a, b, ch = c["before"], c["after"], c["changes"]
        if "text" in ch:
            out.append(f"{q(a)} now reads {q(b)}.")
        moves = [w for w in ("moved", "resized") if w in ch]
        if moves:
            out.append(f"{q(b)} {' and '.join(moves)}.")
        if "kind" in ch and "text" not in ch:
            out.append(f"{q(b)} changed from a {a['kind']} to a {b['kind']}.")
    if d["added"]:
        out.append(
            "Added: " + ", ".join(q(e) for e in d["added"][:8]) + ("…" if len(d["added"]) > 8 else "") + "."
        )
    if d["removed"]:
        out.append(
            "Removed: "
            + ", ".join(q(e) for e in d["removed"][:8])
            + ("…" if len(d["removed"]) > 8 else "")
            + "."
        )
    if palette["added"] or palette["removed"]:
        parts = []
        if palette["added"]:
            parts.append("new colours " + ", ".join(palette["added"]))
        if palette["removed"]:
            parts.append("no longer " + ", ".join(palette["removed"]))
        out.append("Palette: " + "; ".join(parts) + ".")
    return out or ["No differences found in the elements, text or colours."]


def _hex_close(a: str, b: str, tol: int = 24) -> bool:
    ca = [int(a[i : i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i : i + 2], 16) for i in (1, 3, 5)]
    return max(abs(x - y) for x, y in zip(ca, cb)) <= tol


async def compare(owner: str, before_id: str, after_id: str) -> dict:
    if before_id == after_id:
        raise AppError("SAME_ANALYSIS", "Pick two different analyses to compare.", 422)
    _, doc_a, _ = await _load_current(owner, before_id)
    _, doc_b, _ = await _load_current(owner, after_id)
    d = diff_elements(elements(doc_a), elements(doc_b))
    pa, pb = [p.hex.upper() for p in doc_a.palette], [p.hex.upper() for p in doc_b.palette]
    palette = {
        "added": [h for h in pb if not any(_hex_close(h, o) for o in pa)],
        "removed": [h for h in pa if not any(_hex_close(h, o) for o in pb)],
    }
    va, vb = await view(owner, before_id), await view(owner, after_id)

    def side(v: dict, doc) -> dict:
        return {
            "id": v["id"],
            "title": plain_title(doc.title),
            "mode": v["mode"],
            "createdAt": v["createdAt"],
            "image": v["image"],
            "elementCount": len(v["elements"]),
        }

    return {
        "before": side(va, doc_a),
        "after": side(vb, doc_b),
        "sameMode": doc_a.payload.mode == doc_b.payload.mode,
        **d,
        "palette": palette,
        "summary": _sentences(d, palette),
    }
