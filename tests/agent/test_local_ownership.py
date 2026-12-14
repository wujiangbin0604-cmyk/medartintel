"""Use only local, frozen tools. Each client has a separate cookie jar."""
from fastapi.testclient import TestClient
from web.backend.app import app


def test_browser_isolation_and_public_resources():
    with TestClient(app) as a, TestClient(app) as b:
        sid = a.post("/api/agent/sessions", json={}).json()["session_id"]
        beat = a.get("/api/agent/samples").json()["samples"][0]["heartbeat_id"]
        payload = dict(heartbeat_id=beat, session_id=sid, policy_id="fixed_fusion")
        root = "/api/agent/tasks"
        assert b.post(root, json=payload).status_code == 404
        created = a.post(root, json=payload)
        assert created.status_code == 202
        path = root + "/" + created.json()["task_id"]
        for suffix in ("", "/trajectory", "/evidence", "/events", "/report"):
            assert b.get(path + suffix).status_code == 404
        for suffix in ("/cancel", "/attribution"):
            assert b.post(path + suffix).status_code == 404
        private = a.get(path)
        assert private.status_code == 200
        assert not {"_owner", "cache_folder", "failed_provider_metadata"} & private.json().keys()
        policies = a.get("/api/rl/policies").json()["policies"]
        assert all("cache_folder" not in p and "checkpoint" not in p for p in policies)
        assert a.get("/api/paper/unknown").status_code == 404
        assert a.get("/api/paper/pdf").content.startswith(b"%PDF")
