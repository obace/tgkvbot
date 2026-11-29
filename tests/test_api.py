import os
import tempfile
import pytest
from fastapi.testclient import TestClient

# Point DB to a temporary file before importing backend
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["TGBOT_DB"] = _tmp_db.name

from backend.db import init_db
from backend.main import app


@pytest.fixture(scope="module")
def client():
    init_db(_tmp_db.name)
    with TestClient(app) as c:
        yield c
    if os.path.exists(_tmp_db.name):
        os.remove(_tmp_db.name)


def test_auth_and_crud_flow(client: TestClient):
    # 1. Unauthenticated access rejected
    assert client.get("/api/dashboard").status_code == 401

    # 2. Wrong password rejected
    bad = client.post("/api/auth/login", json={"password": "wrong"})
    assert bad.status_code == 401

    # 3. Default password login succeeds
    res = client.post("/api/auth/login", json={"password": "admin"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 4. Batch add codes with duplicates
    b = client.post(
        "/api/codes/batch",
        headers=headers,
        json={"group_id": 1, "raw_text": "CODE_1\nCODE_2\nCODE_1,CODE_3"},
    )
    assert b.status_code == 200
    assert b.json()["added"] == 3
    assert b.json()["skipped"] == 1

    # 5. List codes with search & pagination
    lst = client.get("/api/codes?search=CODE_2", headers=headers)
    assert lst.status_code == 200
    assert lst.json()["total"] == 1
    code_id = lst.json()["items"][0]["id"]

    # 7. Delete single code
    d = client.delete(f"/api/codes/{code_id}", headers=headers)
    assert d.status_code == 200

    # 8. Blacklist add & remove
    bl = client.post("/api/blacklist", headers=headers, json={"tg_user_id": "123456", "reason": "spam"})
    assert bl.status_code == 201
    bl_del = client.delete("/api/blacklist/123456", headers=headers)
    assert bl_del.status_code == 200

    # 9. Settings get & update
    s_get = client.get("/api/settings", headers=headers)
    assert s_get.status_code == 200
    s_put = client.put(
        "/api/settings",
        headers=headers,
        json={
            "service_bot_token": "",
            "notify_bot_token": "",
            "notify_chat_id": "",
            "low_stock_threshold": 10,
            "site_url": "https://example.com",
            "welcome_text": "hi {name}",
            "tutorial_text": "tut",
            "help_text": "help",
        },
    )
    assert s_put.status_code == 200

    # 10. Change password requires correct old password
    cp_bad = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"old_password": "wrong", "new_password": "newpass123"},
    )
    assert cp_bad.status_code == 400
    cp_ok = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"old_password": "admin", "new_password": "newpass123"},
    )
    assert cp_ok.status_code == 200
