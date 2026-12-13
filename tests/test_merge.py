"""Release integration checks for the merged Agent and experience lab."""
import gzip
import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient
import httpx
import pytest

from research_extensions.experience import discovery, runner
from web.backend import experience_lab
from web.backend.app import app

STUDY = Path(__file__).resolve().parents[1] / "results/experience/standard"


def test_frozen_trajectories_are_complete():
    index = json.loads((STUDY / "trajectory_index.json").read_text(encoding="utf8"))
    assert sum(row["count"] for row in index.values()) == 30720
    for seed, expected in index.items():
        with gzip.open(STUDY / f"trajectories_{seed}.jsonl.gz") as stream:
            contents = stream.read()
        assert len(contents.splitlines()) == expected["count"]
        assert hashlib.sha256(contents).hexdigest() == expected["sha256"]


def test_release_serves_agent_and_replays_without_training_data(monkeypatch, tmp_path):
    monkeypatch.delenv("ECG_EXPERIENCE_OUTPUT", raising=False)
    with TestClient(app) as client:
        policies = client.get("/api/rl/policies").json()["policies"]
        assert any(p["algorithm"] == "double_dqn" for p in policies)
        overview = client.get("/api/experience/overview").json()
        assert overview["trajectory_count"] == 30720
        assert overview["candidate_count"] == 10 and overview["validated_count"] == 0
        assert len(overview["evaluations"]) == 18
        sample = client.get("/api/experience/trajectories?seed=17&limit=1").json()
        assert sample["total"] == 6144 and len(sample["items"]) == 1
        beat = client.get("/api/experience/cases").json()["items"][0]
        result = client.post("/api/experience/compare", json={"beat_id": beat}).json()
        assert result["beat_id"] == beat and len(result["waveform"]) == 253
        assert result["active_experiences"] == 0
        monkeypatch.setattr(experience_lab, "ROOT", tmp_path)
        assert not experience_lab.training_ready()
        assert client.post("/api/experience/experiments/run", json={"command": "train"}).status_code == 409
        monkeypatch.setattr(experience_lab, "training_ready", lambda: True)
        monkeypatch.delenv("EXPERIENCE_EXTERNAL_DATA_AUTHORIZED", raising=False)
        assert client.post("/api/experience/discover", json={}).status_code == 409
    with pytest.raises(ValueError, match="read-only"):
        runner.run("standard", STUDY)


def test_discovery_retries_share_the_agent_budget(monkeypatch, tmp_path):
    ledger = tmp_path / "budget.json"
    from src.rl_agent.deployment import provider_v3
    monkeypatch.setattr(provider_v3, "ARTIFACTS", tmp_path)
    monkeypatch.setenv("ECG_LLM_BUDGET_PATH", str(ledger))
    monkeypatch.setenv("ECG_LLM_MAX_REQUESTS", "1")
    monkeypatch.setenv("ECG_LLM_MAX_ATTEMPTS", "2")
    monkeypatch.delenv("ECG_LLM_MAX_COST_USD", raising=False)
    monkeypatch.setenv("EXPERIENCE_BASE_URL", "https://mock.invalid/v1")
    monkeypatch.setenv("EXPERIENCE_API_KEY", "test-only")
    monkeypatch.setenv("EXPERIENCE_MODEL", "test-only")
    monkeypatch.setenv("EXPERIENCE_EXTERNAL_DATA_AUTHORIZED", "1")
    monkeypatch.setattr(discovery, "sleep", lambda _: None)
    calls = []

    def offline(self, url, **kwargs):
        calls.append(url)
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(httpx.Client, "post", offline)
    with pytest.raises(RuntimeError, match="BudgetExceeded"):
        discovery.discover([], tmp_path / "discovery", max_rounds=1)
    assert len(calls) == 1
    state = json.loads(ledger.read_text(encoding="utf8"))
    assert state["requests"] == 1
    assert state["calls"][0]["status"] == "Failed"
    assert state["prompt_tokens"] == state["calls"][0]["reserved_tokens"]
