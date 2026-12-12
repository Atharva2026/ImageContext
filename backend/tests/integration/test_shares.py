"""Read-only share links: public, minimal, revocable."""

from tests.conftest import analyse, as_user

USER = "00000000-0000-4000-8000-0000000000b1"
H = as_user(USER)


async def test_share_link_shows_a_read_only_view_and_can_be_revoked(client):
    a = await analyse(client, "travel-dashboard", USER)
    r = await client.post(f"/api/v1/analyses/{a['id']}/shares", headers=H)
    assert r.status_code == 201, r.text
    share = r.json()
    assert share["url"].endswith(f"/s/{share['token']}") and len(share["token"]) >= 20

    # No auth header at all.
    pub = await client.get(f"/api/v1/public/shares/{share['token']}")
    assert pub.status_code == 200, pub.text
    body = pub.json()
    assert body["title"] == a["title"] and body["tables"] and body["elements"]
    assert {"chat", "costUsd", "projectId", "id", "imageId", "customInstructions"}.isdisjoint(body)
    assert set(body["image"]) == {"url", "width", "height", "filename"}
    img = await client.get(body["image"]["url"].replace("http://localhost:8000", ""))
    assert img.status_code == 200

    listed = (await client.get(f"/api/v1/analyses/{a['id']}/shares", headers=H)).json()
    assert listed[0]["views"] == 1

    other = as_user("00000000-0000-4000-8000-0000000000b2")
    assert (await client.delete(f"/api/v1/shares/{share['id']}", headers=other)).status_code == 404
    assert (await client.post(f"/api/v1/analyses/{a['id']}/shares", headers=other)).status_code == 404

    assert (await client.delete(f"/api/v1/shares/{share['id']}", headers=H)).status_code == 204
    assert (await client.get(f"/api/v1/public/shares/{share['token']}")).status_code == 404
    assert (await client.get(f"/api/v1/analyses/{a['id']}/shares", headers=H)).json() == []


async def test_unknown_and_malformed_tokens_are_not_found(client):
    for token in ("x" * 24, "short", "../../etc/passwd-aaaaaaaaaaaaaa"):
        assert (await client.get(f"/api/v1/public/shares/{token}")).status_code == 404


async def test_deleting_the_image_kills_the_link(client):
    a = await analyse(client, "login-screen", USER)
    share = (await client.post(f"/api/v1/analyses/{a['id']}/shares", headers=H)).json()
    assert (await client.delete(f"/api/v1/images/{a['imageId']}", headers=H)).status_code == 204
    assert (await client.get(f"/api/v1/public/shares/{share['token']}")).status_code == 404
