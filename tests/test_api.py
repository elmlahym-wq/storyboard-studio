import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.schemas import Storyboard
from tests.fakes import FakeAPI

client = TestClient(main.app)
DEMO = json.loads((Path(main.ROOT) / "examples" / "demo_storyboard.json").read_text(encoding="utf-8"))
BRIEF = {"idea": "Promote a free phone filmmaking workshop.", "duration_seconds": 20}


def events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_index_and_status(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert client.get("/").status_code == 200
    assert client.get("/api/status").json()["live"] is False


def test_generate_without_key_is_refused(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    r = client.post("/api/generate", json=BRIEF)
    assert r.status_code == 503


def test_generate_streams_events(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-only-key")
    api = FakeAPI()
    main.app.dependency_overrides[main.get_client] = api.client
    try:
        r = client.post("/api/generate", json=BRIEF)
    finally:
        main.app.dependency_overrides.clear()
    assert r.headers["content-type"].startswith("text/event-stream")
    evs = events(r)
    assert evs[-1]["type"] == "result"
    Storyboard.model_validate(evs[-1]["storyboard"])


def test_invalid_brief_rejected():
    assert client.post("/api/generate", json={"idea": "short", "duration_seconds": 5}).status_code == 422


def test_demo_replays_sample():
    evs = events(client.get("/api/demo"))
    assert [e["stage"] for e in evs if e["type"] == "stage" and e["status"] == "done"] == \
        ["concept", "script", "storyboard", "review"]
    assert evs[-1]["storyboard"]["sample"] is True


def test_exports():
    srt = client.post("/api/export/srt", json=DEMO)
    assert srt.status_code == 200
    assert srt.text.startswith("1\n00:00:00,000 --> 00:00:02,000\n")
    prompts = client.post("/api/export/prompts", json=DEMO)
    assert "## Shot 8" in prompts.text and "attachment" in prompts.headers["content-disposition"]
