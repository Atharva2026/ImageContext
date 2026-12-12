"""Study material without a model: flashcards and quiz questions built from the facts an analysis already
holds (diagram links, chart values, table rows, note lines). Plain, but every item is grounded."""

from __future__ import annotations

import hashlib


def _order(items: list[str], salt: str) -> list[str]:
    """A fixed, unsorted-looking order, so the right answer is not always first."""
    return sorted(items, key=lambda s: hashlib.sha1(f"{salt}|{s}".encode()).hexdigest())


def _num(v: float) -> str:
    return f"{v:g}"


def build(analyses: list[dict]) -> dict:
    cards: list[dict] = []
    questions: list[dict] = []
    entity_names = sorted(
        {n for a in analyses for r in a.get("relationships", []) for n in (r["from"], r["to"]) if n}
    )

    for a in analyses:
        aid, title = a["analysis_id"], a["title"]
        facts = a.get("facts", [])
        first = next((f["ref"] for f in facts if f["role"] == "heading"), facts[0]["ref"] if facts else None)
        if first and a.get("summary"):
            cards.append(
                {
                    "front": f"What does “{title}” show?",
                    "back": a["summary"],
                    "analysis_id": aid,
                    "ref_ids": [first],
                }
            )

        for r in a.get("relationships", []):
            back = f"“{r['to']}”" + (f" ({r['label']})" if r.get("label") else "")
            cards.append(
                {
                    "front": f"In “{title}”, what does “{r['from']}” lead to?",
                    "back": back,
                    "analysis_id": aid,
                    "ref_ids": r["refs"],
                }
            )
            wrong = [n for n in entity_names if n not in (r["to"], r["from"])][:3]
            if len(wrong) == 3:
                opts = _order([r["to"], *wrong], r["from"])
                questions.append(
                    {
                        "question": f"In “{title}”, where does “{r['from']}” go next?",
                        "options": opts,
                        "answer": opts.index(r["to"]),
                        "explanation": f"The diagram draws an arrow from “{r['from']}” to “{r['to']}”.",
                        "analysis_id": aid,
                        "ref_ids": r["refs"],
                    }
                )

        chart = a.get("chart") or {}
        unit = f" {chart['unit']}" if chart.get("unit") else ""
        for s in a.get("series", []):
            pts = s["points"]
            for x, y in pts:
                cards.append(
                    {
                        "front": f"{chart.get('title') or title}: {s['name']} in {x}?",
                        "back": f"{_num(y)}{unit}",
                        "analysis_id": aid,
                        "ref_ids": [s["ref"]],
                    }
                )
            if len(pts) >= 3:
                best = max(pts, key=lambda p: p[1])
                others = [p[0] for p in pts if p[0] != best[0]][:3]
                xs = _order([best[0], *others], s["name"])
                questions.append(
                    {
                        "question": f"{chart.get('title') or title}: which {chart.get('x') or 'point'} has the highest {s['name']}?",
                        "options": xs,
                        "answer": xs.index(best[0]),
                        "explanation": f"{best[0]} is highest at {_num(best[1])}{unit}.",
                        "analysis_id": aid,
                        "ref_ids": [s["ref"]],
                    }
                )

        for t in a.get("tables", []):
            rows = t["rows"][1:] if t.get("has_header") else t["rows"]
            name = t.get("caption") or title
            for row in rows:
                if len(row) >= 2 and row[0]:
                    cards.append(
                        {
                            "front": f"{name}: {row[0]}?",
                            "back": " · ".join(c for c in row[1:] if c),
                            "analysis_id": aid,
                            "ref_ids": [t["ref"]],
                        }
                    )
            keyed = [r for r in rows if len(r) >= 2 and r[0] and r[-1]]
            if len(keyed) >= 3:
                target = keyed[0]
                opts = _order([r[0] for r in keyed[:4]], name)
                questions.append(
                    {
                        "question": f"{name}: which entry has “{target[-1]}”?",
                        "options": opts,
                        "answer": opts.index(target[0]),
                        "explanation": f"The row for {target[0]} reads: {' · '.join(target[1:])}.",
                        "analysis_id": aid,
                        "ref_ids": [t["ref"]],
                    }
                )

        if a.get("mode") == "document":
            for f in [f for f in facts if f["role"] in ("body", "list_item") and len(f["text"].split()) >= 4][
                :6
            ]:
                words = f["text"].split()
                cut = max(2, len(words) // 2)
                cards.append(
                    {
                        "front": f"Finish the line from “{title}”: “{' '.join(words[:cut])} …”",
                        "back": " ".join(words[cut:]),
                        "analysis_id": aid,
                        "ref_ids": [f["ref"]],
                    }
                )
    return {"cards": cards, "questions": questions}
