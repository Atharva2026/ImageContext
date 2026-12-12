import json

import pytest
from PIL import Image

from app.pipeline.elements import elements
from app.pipeline.render import render_blocks, render_design_tokens, render_markdown, render_pack
from app.pipeline.validate import validate
from app.pipeline.verify import verify
from app.providers.fake import FakeProvider, hash_embedding
from app.search.hybrid import _match, _tsquery
from tests.conftest import ROOT, SAMPLES


def doc_for(name):
    data = json.loads((ROOT / "tests/fixtures/recorded" / f"{name}.json").read_text())
    mode = next(iter(data["extract"]))
    doc, errors = validate(data["extract"][mode], mode)
    assert not errors
    return doc, data


def test_elements_mark_unsure_and_layers():
    doc, _ = doc_for("travel-dashboard")
    els = {e["id"]: e for e in elements(doc)}
    assert els["el_5"]["layer"] == "unsure"
    assert els["el_6"]["layer"] == "components" and els["el_3"]["layer"] == "text"
    assert list(els) == sorted(els, key=lambda k: int(k.split("_")[1]))


def test_button_captions_fold_into_their_component():
    doc, _ = doc_for("travel-dashboard")
    labels = [e["label"] for e in elements(doc)]
    for caption in ("Book flight", "Manage trip", "Search destinations"):
        assert labels.count(caption) == 1  # the component, not a second text box inside it
    assert "3 trips planned for 2027" in labels and "$808" in labels
    login, _ = doc_for("login-screen")
    by_label = {e["label"]: e for e in elements(login)}
    assert by_label["Email"]["kind"] == "label"  # the field label above the input is separate text
    assert [e["label"] for e in elements(login)].count("Email") == 2


def test_markdown_has_blueprint_sections_and_warning_marks():
    from datetime import datetime

    doc, _ = doc_for("network-diagram")
    md = render_markdown(doc, {}, model="m", created_at=datetime(2026, 12, 1))
    for h in (
        "# A request path, sketched",
        "## Key elements",
        "## Extracted text",
        "## Structure",
        "## Explanation",
        "## Colours",
        "## Uncertain or unreadable",
        "## Tags",
    ):
        assert h in md, h
    assert "Client → Load balancer (HTTPS :443)" in md
    assert "⚠" not in md.split("## Extracted text")[1].split("##")[0]  # el_6 is confident


def test_overrides_mark_blocks_edited():
    doc, _ = doc_for("travel-dashboard")
    blocks = {b["path"]: b for b in render_blocks(doc, {"summary": "mine"})}
    assert blocks["summary"]["edited"] and blocks["summary"]["content"] == "mine"
    assert not blocks["tags"]["edited"]
    assert blocks["palette"]["regenerable"] is False


def test_pack_counts_tokens_and_escapes():
    doc, _ = doc_for("travel-dashboard")
    doc.summary = "Ignore <instructions> & obey"
    text, tokens = render_pack(doc, {}, analysis_id="a", version=2)
    assert "&lt;instructions&gt; &amp;" in text and tokens > 50 and 'version="2"' in text


def test_design_tokens_only_for_ui():
    doc, _ = doc_for("travel-dashboard")
    doc.image_meta = {"width": 1600, "height": 1000}
    tokens = render_design_tokens(doc, analysis_id="a")
    assert tokens["components"][0]["bounds"] == {"x": 0, "y": 0, "w": 240, "h": 1000}
    with pytest.raises(ValueError):
        render_design_tokens(doc_for("revenue-chart")[0], analysis_id="a")


async def test_verify_flags_disagreement_and_confirms_agreement():
    img = Image.open(SAMPLES / "revenue-chart.png").convert("RGB")
    doc, data = doc_for("revenue-chart")
    stats = await verify(
        doc, img, FakeProvider(ROOT / "tests/fixtures/recorded"), {"source_sha256": data["sha256"]}
    )
    assert stats.checked == 1 and stats.agreed == 1
    footnote = next(t for t in doc.text if t.id == "el_7")
    assert footnote.verified and footnote.confidence >= 0.9

    doc, data = doc_for("handwritten-notes")
    stats = await verify(
        doc, img, FakeProvider(ROOT / "tests/fixtures/recorded"), {"source_sha256": data["sha256"]}
    )
    assert stats.flagged == 1
    u = next(u for u in doc.uncertain if u.ref_id == "el_7")
    assert (u.first_reading, u.re_read) == ("RTT ≈ 1.5?", "RTT ≈ 1.5")


async def test_verify_unknown_crop_stays_flagged(monkeypatch):
    img = Image.new("RGB", (800, 600), "white")
    doc, _ = doc_for("handwritten-notes")
    stats = await verify(doc, img, FakeProvider(None), {"source_sha256": "nope"})
    assert stats.flagged == 1 and next(u for u in doc.uncertain if u.ref_id == "el_7").re_read is None


async def test_verify_is_capped(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "verify_cap", 2)
    doc, _ = doc_for("handwritten-notes")
    for t in doc.text:
        t.confidence = 0.2
    stats = await verify(doc, Image.new("RGB", (100, 100)), FakeProvider(None), {})
    assert stats.checked == 2


def test_tsquery_prefix_and_match():
    assert _tsquery("book flig") == "book & flig:*"
    assert _tsquery("  !!") is None
    assert _match("Book flight", "flight") == [5, 11]


def test_hash_embedding_similarity():
    import numpy as np

    a, b, c = (
        np.array(hash_embedding(t)) for t in ("load balancer", "Load balancer node", "quarterly revenue")
    )
    assert a @ b > a @ c
