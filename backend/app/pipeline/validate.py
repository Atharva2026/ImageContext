"""Stage 7: Pydantic parse, then semantic checks that look at meaning, not just shape (blueprint §5).

`validate()` returns (doc, errors). Errors are short sentences fed back to the model on the one retry.
`salvage()` keeps what validated when retries are exhausted, so the analysis can be stored as "partial".
"""

from __future__ import annotations

import copy
import re
from collections.abc import Iterator

from pydantic import ValidationError

from app.schemas.context import ContextDoc

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
ID = re.compile(r"^el_\d+$")


def evidence_items(doc: dict) -> Iterator[tuple[str, dict]]:
    """Every evidence-bearing item in a raw (dict) document with its JSON path."""
    for i, it in enumerate(doc.get("text") or []):
        yield f"text[{i}]", it
    for i, it in enumerate(doc.get("tables") or []):
        if isinstance(it, dict):
            yield f"tables[{i}]", it
    payload = doc.get("payload") or {}
    for key in ("regions", "components", "entities", "equations", "figures", "series", "objects"):
        for i, it in enumerate(payload.get(key) or []):
            if isinstance(it, dict):
                yield f"payload.{key}[{i}]", it


def _box_errors(path: str, box) -> list[str]:
    if box is None:
        return []
    if not isinstance(box, list) or len(box) != 4 or not all(isinstance(v, int | float) for v in box):
        return [f"{path}.box_2d must be four integers [ymin, xmin, ymax, xmax]."]
    ymin, xmin, ymax, xmax = box
    errs = []
    if any(v < 0 or v > 1000 for v in box):
        errs.append(f"{path}.box_2d {box} is outside 0-1000.")
    if ymin >= ymax or xmin >= xmax:
        errs.append(f"{path}.box_2d {box} needs ymin < ymax and xmin < xmax (y comes first).")
    return errs


def _iou(a: list[int], b: list[int]) -> float:
    y1, x1 = max(a[0], b[0]), max(a[1], b[1])
    y2, x2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, y2 - y1) * max(0, x2 - x1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def semantic_errors(doc: dict) -> list[str]:
    errs: list[str] = []
    ids: dict[str, str] = {}
    for path, it in evidence_items(doc):
        el_id = it.get("id")
        if not isinstance(el_id, str) or not ID.match(el_id):
            errs.append(f'{path}.id "{el_id}" must look like "el_<n>".')
        elif el_id in ids:
            errs.append(f'{path}.id "{el_id}" is already used by {ids[el_id]}; ids must be unique.')
        else:
            ids[el_id] = path
        errs.extend(_box_errors(path, it.get("box_2d")))

    if not str(doc.get("summary") or "").strip():
        errs.append("summary must not be empty.")

    # duplicated text items: same text at (nearly) the same place
    texts = [t for t in doc.get("text") or [] if isinstance(t, dict)]
    for i, a in enumerate(texts):
        for b in texts[i + 1 :]:
            same = str(a.get("text", "")).strip().lower() == str(b.get("text", "")).strip().lower()
            if same and a.get("text") != "UNREADABLE":
                boxes = a.get("box_2d"), b.get("box_2d")
                if None in boxes or _iou(*boxes) > 0.8:  # type: ignore[arg-type]
                    errs.append(
                        f'text item "{a.get("text")}" is listed twice ({a.get("id")}, {b.get("id")}).'
                    )

    payload = doc.get("payload") or {}
    mode = payload.get("mode")
    required = {
        "ui": ("components", "payload.components"),
        "diagram": ("entities", "payload.entities"),
        "chart": ("series", "payload.series"),
        "general": ("objects", "payload.objects"),
    }
    if mode in required:
        key, label = required[mode]
        if not payload.get(key) and not (mode == "general" and doc.get("text")):
            errs.append(f"{label} must not be empty.")
    if mode == "document" and not doc.get("text"):
        errs.append("text must not be empty for a document.")

    for i, rel in enumerate(payload.get("relationships") or []):
        for end in ("from_id", "to_id"):
            if rel.get(end) not in ids:
                errs.append(f'payload.relationships[{i}].{end} "{rel.get(end)}" is not an existing id.')
    for i, comp in enumerate(payload.get("components") or []):
        if comp.get("parent_id") and comp["parent_id"] not in ids:
            errs.append(f'payload.components[{i}].parent_id "{comp["parent_id"]}" is not an existing id.')
    for i, u in enumerate(doc.get("uncertain") or []):
        if u.get("ref_id") and u["ref_id"] not in ids:
            errs.append(f'uncertain[{i}].ref_id "{u["ref_id"]}" is not an existing id.')
    for i, p in enumerate(doc.get("palette") or []):
        if not HEX.match(str(p.get("hex", ""))):
            errs.append(f'palette[{i}].hex "{p.get("hex")}" is not #RRGGBB.')
    return errs


def _normalise(raw: dict, mode: str) -> dict:
    """Force the routed mode; accept tables where older prompts put them (document payload)."""
    raw = copy.deepcopy(raw)
    payload = raw.setdefault("payload", {}) if isinstance(raw.get("payload"), dict) else {}
    raw["payload"] = payload
    payload["mode"] = mode
    if isinstance(payload.get("tables"), list):
        raw["tables"] = (raw.get("tables") or []) + payload.pop("tables")
    for t in raw.get("tables") or []:
        # Ragged rows are a reading slip, not a reason to reject the table: pad them.
        rows = t.get("rows") if isinstance(t, dict) else None
        if isinstance(rows, list) and rows and all(isinstance(r, list) for r in rows):
            width = max(len(r) for r in rows)
            t["rows"] = [[str(c) for c in r] + [""] * (width - len(r)) for r in rows]
    return raw


def validate(raw: dict | None, mode: str) -> tuple[ContextDoc | None, list[str]]:
    if raw is None:
        return None, ["The output was not valid JSON."]
    raw = _normalise(raw, mode)
    try:
        doc = ContextDoc.model_validate(raw)
    except ValidationError as exc:
        return None, [
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors(include_url=False)[:12]
        ]
    errs = semantic_errors(doc.model_dump())
    return (doc, []) if not errs else (None, errs)


def salvage(raw: dict | None, mode: str) -> ContextDoc | None:
    """Drop or neutralise what failed validation and keep the rest. Returns None if nothing usable."""
    if not isinstance(raw, dict):
        return None
    doc = copy.deepcopy(raw)
    doc.setdefault("image_type", "image")
    doc.setdefault("title", "A partial {analysis}")
    doc["summary"] = str(doc.get("summary") or "Only part of this image could be analysed.")
    doc = _normalise(doc, mode)
    for key in ("text", "tags", "uncertain", "tables"):
        if not isinstance(doc.get(key), list):
            doc[key] = []
    payload = doc["payload"]
    from app.schemas.context import Table

    def _ok_table(t) -> bool:
        try:
            Table.model_validate(t)
            return True
        except ValidationError:
            return False

    doc["tables"] = [t for t in doc["tables"] if _ok_table(t)]

    seen: set[str] = set()
    n = 1000
    for path, it in list(evidence_items(doc)):
        if _box_errors(path, it.get("box_2d")):
            it["box_2d"] = None
        if not isinstance(it.get("id"), str) or not ID.match(it["id"]) or it["id"] in seen:
            n += 1
            it["id"] = f"el_{n}"
        seen.add(it["id"])
        try:
            it["confidence"] = min(1.0, max(0.0, float(it.get("confidence", 0.3))))
        except (TypeError, ValueError):
            it["confidence"] = 0.3
    if "relationships" in payload:
        payload["relationships"] = [
            r
            for r in payload.get("relationships") or []
            if r.get("from_id") in seen and r.get("to_id") in seen
        ]
    for comp in payload.get("components") or []:
        if comp.get("parent_id") not in seen:
            comp["parent_id"] = None
    doc["uncertain"] = [u for u in doc["uncertain"] if not u.get("ref_id") or u.get("ref_id") in seen]

    try:
        return ContextDoc.model_validate(doc)
    except ValidationError:
        pass
    # Last resort: keep envelope text and drop the payload's invalid lists item by item.
    from app.schemas.context import PAYLOADS

    cls = PAYLOADS[mode]
    clean_payload: dict = {"mode": mode}
    for name in cls.model_fields:
        if name == "mode":
            continue
        value = payload.get(name)
        if isinstance(value, list):
            ok = []
            for item in value:
                try:
                    cls.model_validate({**_empty_payload(mode), name: [item]})
                    ok.append(item)
                except ValidationError:
                    continue
            clean_payload[name] = ok
        else:
            clean_payload[name] = value if value is not None else _empty_payload(mode).get(name)
    doc["payload"] = clean_payload
    doc["text"] = [t for t in doc["text"] if _valid_text(t)]
    try:
        return ContextDoc.model_validate(doc)
    except ValidationError:
        return None


def _valid_text(item) -> bool:
    from app.schemas.context import TextItem

    try:
        TextItem.model_validate(item)
        return True
    except ValidationError:
        return False


def _empty_payload(mode: str) -> dict:
    return {
        "ui": {
            "layout_type": "unknown",
            "regions": [],
            "components": [],
            "typography_hints": [],
            "interactions": [],
        },
        "diagram": {"entities": [], "relationships": [], "process_steps": [], "explanation": ""},
        "document": {"handwritten": False, "language": "und", "equations": [], "figures": []},
        "chart": {
            "chart_type": "other",
            "title": None,
            "x_axis": {},
            "y_axis": {},
            "series": [],
            "trends": [],
            "explanation": "",
        },
        "general": {"scene": "", "objects": []},
    }[mode] | {"mode": mode}
