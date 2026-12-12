"""Compare two analyses: elements paired by label, then by place; the rest added or removed."""

from app.services.compare import diff_elements
from tests.conftest import analyse, as_user

USER = "00000000-0000-4000-8000-0000000000d7"
H = as_user(USER)


def el(id_, label, box, kind="button", layer="components"):
    return {"id": id_, "label": label, "box_2d": box, "kind": kind, "layer": layer, "confidence": 0.9}


def test_diff_pairs_by_label_then_by_place():
    before = [
        el("el_1", "Save", [100, 100, 150, 200]),
        el("el_2", "Cancel", [100, 220, 150, 320]),
        el("el_3", "Hello", [10, 10, 40, 300], "heading", "text"),
        el("el_4", "Header", [0, 0, 60, 1000], "region"),
    ]
    after = [
        el("el_9", "Save", [400, 100, 450, 200]),  # same label, moved
        el("el_8", "Hi there", [10, 10, 40, 290], "heading", "text"),  # same place, new text
        el("el_7", "Help", [800, 800, 850, 900]),  # new
    ]
    d = diff_elements(before, after)
    assert [c["changes"] for c in d["changed"]] == [["moved"], ["text"]]
    assert [e["label"] for e in d["added"]] == ["Help"]
    assert [e["label"] for e in d["removed"]] == ["Cancel"]  # the region is layout, not compared
    assert d["unchanged"] == 0


async def test_compare_two_versions_of_a_dashboard(client):
    v1 = await analyse(client, "travel-dashboard", USER)
    v2 = await analyse(client, "travel-dashboard-v2", USER)
    r = await client.get("/api/v1/compare", params={"before": v1["id"], "after": v2["id"]}, headers=H)
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["sameMode"] and c["before"]["id"] == v1["id"] and c["after"]["image"]["url"]
    changed = {x["before"]["label"]: (x["after"]["label"], x["changes"]) for x in c["changed"]}
    assert changed == {
        "Good morning, Mira": ("Good evening, Mira", ["text"]),
        "Book flight": ("Book now", ["text", "resized"]),
    }
    assert [e["label"] for e in c["removed"]] == ["Manage trip"]
    assert [e["label"] for e in c["added"]] == ["Price alert on"]
    assert c["unchanged"] > 30
    assert c["summary"][0] == "“Good morning, Mira” now reads “Good evening, Mira”."
    assert "Removed: “Manage trip”." in c["summary"]

    same = await client.get("/api/v1/compare", params={"before": v1["id"], "after": v1["id"]}, headers=H)
    assert same.status_code == 422
    other = await client.get(
        "/api/v1/compare",
        params={"before": v1["id"], "after": v2["id"]},
        headers=as_user("00000000-0000-4000-8000-0000000000d8"),
    )
    assert other.status_code == 404
