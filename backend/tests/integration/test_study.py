"""Study sets: flashcards and quiz questions grounded in a project's analyses."""

from app.services.study import _clean
from tests.conftest import as_user, drain, upload

USER = "00000000-0000-4000-8000-0000000000a5"
H = as_user(USER)


async def _project_with(client, *names: str) -> str:
    p = (await client.post("/api/v1/projects", json={"name": "Networks week 6"}, headers=H)).json()
    for n in names:
        img = await upload(client, n, USER)
        r = await client.post(
            "/api/v1/analyses", json={"image_id": img["id"], "project_id": p["id"]}, headers=H
        )
        assert r.status_code == 202
    await drain()
    return p["id"]


async def test_study_set_is_grounded_in_the_project(client):
    pid = await _project_with(client, "network-diagram", "revenue-chart", "travel-dashboard")
    assert (await client.get(f"/api/v1/projects/{pid}/study", headers=H)).status_code == 404
    r = await client.post(f"/api/v1/projects/{pid}/study", headers=H)
    assert r.status_code == 201, r.text
    s = r.json()
    assert len(s["cards"]) >= 10 and len(s["questions"]) >= 3
    # Every card and question resolves to a box on its source image.
    for item in s["cards"] + s["questions"]:
        src = s["sources"][item["analysisId"]]
        assert item["refIds"] and all(ref in src["boxes"] for ref in item["refIds"]), item
    fronts = [c["front"] for c in s["cards"]]
    assert "Revenue by quarter, 2026: Revenue 2026 in Q4?" in fronts
    assert any("Hotel Avenida" in f for f in fronts)
    q = next(q for q in s["questions"] if "highest" in q["question"])
    assert q["options"][q["answer"]] == "Q4"
    assert (await client.get(f"/api/v1/projects/{pid}/study", headers=H)).json()["id"] == s["id"]
    other = as_user("00000000-0000-4000-8000-0000000000a6")
    assert (await client.get(f"/api/v1/projects/{pid}/study", headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/projects/{pid}/study", headers=other)).status_code == 404


async def test_empty_project_and_ungrounded_model_output(client, fresh_provider):
    p = (await client.post("/api/v1/projects", json={"name": "Empty"}, headers=H)).json()
    r = await client.post(f"/api/v1/projects/{p['id']}/study", headers=H)
    assert r.status_code == 422 and r.json()["error"]["code"] == "NOTHING_TO_STUDY"

    pid = await _project_with(client, "login-screen")
    fresh_provider.scripted["complete_json"] = [
        {
            "parsed": {
                "cards": [{"front": "Invented?", "back": "Yes", "analysis_id": "nope", "ref_ids": ["el_1"]}],
                "questions": [],
            }
        }
    ]
    r = await client.post(f"/api/v1/projects/{pid}/study", headers=H)
    assert r.status_code == 422 and r.json()["error"]["code"] == "STUDY_EMPTY"


def test_clean_drops_bad_refs_options_and_duplicates():
    valid = {"a1": {"el_1", "el_2"}}
    cards, qs = _clean(
        {
            "cards": [
                {"front": "Q", "back": "A", "analysis_id": "a1", "ref_ids": ["el_1", "el_9"]},
                {"front": "q", "back": "dup", "analysis_id": "a1", "ref_ids": ["el_1"]},
                {"front": "Z", "back": "A", "analysis_id": "a1", "ref_ids": ["el_9"]},
            ],
            "questions": [
                {
                    "question": "ok?",
                    "options": ["a", "b", "c", "d"],
                    "answer": 2,
                    "explanation": "",
                    "analysis_id": "a1",
                    "ref_ids": ["el_2"],
                },
                {
                    "question": "dup opts",
                    "options": ["a", "a", "c"],
                    "answer": 0,
                    "explanation": "",
                    "analysis_id": "a1",
                    "ref_ids": ["el_2"],
                },
                {
                    "question": "bad answer",
                    "options": ["a", "b", "c"],
                    "answer": 3,
                    "explanation": "",
                    "analysis_id": "a1",
                    "ref_ids": ["el_2"],
                },
            ],
        },
        valid,
    )
    assert [c["refIds"] for c in cards] == [["el_1"]]
    assert [q["question"] for q in qs] == ["ok?"]
