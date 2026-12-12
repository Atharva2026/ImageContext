import copy
import json

from app.pipeline.validate import salvage, semantic_errors, validate
from app.schemas.context import CODE_OWNED, load_doc, model_schema, section_schema


def fixture(name="network-diagram"):
    from tests.conftest import ROOT

    data = json.loads((ROOT / "tests/fixtures/recorded" / f"{name}.json").read_text())
    mode = next(iter(data["extract"]))
    return copy.deepcopy(data["extract"][mode]), mode


def _keys(node, out):
    if isinstance(node, dict):
        out.update(node.get("properties", {}).keys())
        for v in node.values():
            _keys(v, out)
    elif isinstance(node, list):
        for v in node:
            _keys(v, out)
    return out


def test_model_schema_has_no_code_owned_fields_or_refs():
    for mode in ("ui", "diagram", "document", "chart", "general"):
        schema = model_schema(mode)
        assert not (_keys(schema, set()) & CODE_OWNED), mode
        assert "$ref" not in json.dumps(schema)
        assert schema["properties"]["payload"]["properties"]["mode"]["const"] == mode


def test_section_schema_wraps_value():
    s = section_schema("diagram", "payload.relationships")
    assert s["required"] == ["value"] and s["properties"]["value"]["type"] == "array"


def test_valid_fixture_passes():
    raw, mode = fixture()
    doc, errors = validate(raw, mode)
    assert errors == [] and doc is not None and doc.payload.mode == "diagram"


def test_semantic_checks_catch_meaning_errors():
    raw, mode = fixture()
    raw["payload"]["entities"][0]["box_2d"] = [500, 10, 400, 90]  # ymin > ymax
    raw["payload"]["entities"][1]["box_2d"] = [0, 0, 1200, 50]  # out of range
    raw["payload"]["entities"][2]["id"] = "el_1"  # duplicate id
    raw["payload"]["relationships"].append({"from_id": "el_1", "to_id": "el_99", "label": None})
    raw["uncertain"].append({"ref_id": "el_42", "note": "?"})
    raw["summary"] = " "
    errors = semantic_errors(raw)
    text = " ".join(errors)
    for needle in (
        "ymin < ymax",
        "outside 0-1000",
        "already used",
        "el_99",
        "el_42",
        "summary must not be empty",
    ):
        assert needle in text, needle


def test_duplicate_text_items_are_flagged():
    raw, mode = fixture("handwritten-notes")
    raw["text"].append({**raw["text"][0], "id": "el_50"})
    doc, errors = validate(raw, mode)
    assert doc is None and any("listed twice" in e for e in errors)


def test_empty_required_section_fails():
    raw, mode = fixture("travel-dashboard")
    raw["payload"]["components"] = []
    _, errors = validate(raw, mode)
    assert any("payload.components must not be empty" in e for e in errors)


def test_salvage_keeps_what_validated():
    raw, mode = fixture()
    raw["payload"]["entities"][0]["box_2d"] = [900, 0, 100, 50]
    raw["payload"]["relationships"].append({"from_id": "el_1", "to_id": "nope", "label": None})
    raw["payload"]["entities"][1]["confidence"] = "high"
    doc = salvage(raw, mode)
    assert doc is not None
    assert doc.payload.entities[0].box_2d is None
    assert all(r.to_id != "nope" for r in doc.payload.relationships)
    assert len(doc.payload.entities) == 6


def test_salvage_gives_up_on_garbage():
    assert salvage(None, "ui") is None
    assert salvage("not json", "ui") is None  # type: ignore[arg-type]


def test_v1_documents_are_migrated():
    doc = load_doc({"schema_version": "1.0", "summary": "old", "tags": ["a"], "confidence_notes": ["blurry"]})
    assert doc.schema_version == "2.1" and doc.uncertain[0].note == "blurry" and doc.payload.mode == "general"


def test_v2_0_document_tables_move_to_the_top_level():
    old = {
        "schema_version": "2.0",
        "image_type": "page",
        "title": "A {page}",
        "summary": "s",
        "text": [],
        "tags": [],
        "uncertain": [],
        "payload": {
            "mode": "document",
            "handwritten": False,
            "language": "en",
            "equations": [],
            "figures": [],
            "tables": [{"id": "el_1", "box_2d": None, "confidence": 0.9, "rows": [["a", "b"]]}],
        },
    }
    doc = load_doc(old)
    assert doc.schema_version == "2.1" and doc.tables[0].rows == [["a", "b"]]
    assert old["payload"]["tables"]  # the stored dict is not mutated


def test_tables_are_accepted_from_old_prompts_and_ragged_rows_padded():
    raw = {
        "image_type": "page",
        "title": "A {page}",
        "summary": "s",
        "text": [
            {"id": "el_2", "box_2d": [10, 10, 40, 300], "confidence": 0.9, "text": "Name", "role": "label"}
        ],
        "tags": [],
        "uncertain": [],
        "payload": {
            "mode": "document",
            "handwritten": False,
            "language": "en",
            "equations": [],
            "figures": [],
            "tables": [
                {
                    "id": "el_1",
                    "box_2d": [10, 10, 200, 900],
                    "confidence": 0.8,
                    "has_header": True,
                    "rows": [["Name", "Qty", "Price"], ["Tea", "2"]],
                }
            ],
        },
    }
    doc, errs = validate(raw, "document")
    assert not errs and doc.tables[0].rows[1] == ["Tea", "2", ""] and doc.tables[0].has_header
