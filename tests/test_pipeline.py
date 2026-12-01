import asyncio

from app import pipeline
from app.schemas import Brief
from tests.fakes import FakeAPI, shot
from app.schemas import Shot

BRIEF = Brief(idea="Promote a free phone filmmaking workshop for young people.", duration_seconds=20,
              language="palestinian_arabic")


def collect(api: FakeAPI) -> list[dict]:
    async def go():
        return [e async for e in pipeline.run(BRIEF, api.client())]
    return asyncio.run(go())


def test_full_pipeline_through_real_sdk():
    api = FakeAPI()
    events = collect(api)

    stages = [(e["stage"], e["status"]) for e in events if e["type"] == "stage"]
    assert stages == [(s, st) for s in ("concept", "script", "storyboard", "review") for st in ("started", "done")]

    result = events[-1]
    assert result["type"] == "result"
    board = result["storyboard"]
    # The review stage's corrected shots are used, with computed start times.
    assert [s["start_seconds"] for s in board["shots"]] == [0.0, 4.0]
    assert board["total_seconds"] == 20.0
    assert board["review_notes"] == ["Lengthened shot 1 to 4s"]
    assert result["usage"]["cache_read"] == 1500 * 3  # stages 2-4 read the cached system prompt
    assert result["cost"] == pipeline.estimate_cost(pipeline.MODEL, result["usage"])


def test_cost_estimate_and_cache_savings():
    usage = {"input": 400, "output": 200, "cache_read": 4500, "cache_write": 1500}
    cost = pipeline.estimate_cost("claude-opus-5-5", usage)
    # 400*$4 + 200*$20 + 4500*$0.20 + 1500*$5, per million tokens
    assert cost == {"usd": 0.014, "saved_usd": 0.0156}
    assert pipeline.estimate_cost("unknown-model", usage) is None


def test_requests_use_cache_schema_and_fallback():
    api = FakeAPI()
    collect(api)
    assert len(api.requests) == 4
    for r in api.requests:
        body = r["body"]
        assert r["path"] == "/v1/messages"
        assert body["model"] == pipeline.MODEL
        assert body["system"][0]["cache_control"] == {"type": "ephemeral"}
        assert body["system"][0]["text"] == pipeline.prompts.SYSTEM_PROMPT  # identical every stage -> cacheable
        assert body["output_config"]["effort"] == pipeline.EFFORT
        assert body["output_config"]["format"]["type"] == "json_schema"
        assert body["fallbacks"] == "default"
        assert pipeline.FALLBACK_BETA in r["headers"]["anthropic-beta"]
        assert "thinking" not in body or body["thinking"]["type"] == "adaptive"


def test_review_prompt_gets_code_measured_timing():
    api = FakeAPI()
    collect(api)
    review_prompt = api.requests[3]["body"]["messages"][0]["content"]
    assert "Shot 1: voiceover needs" in review_prompt


def test_refusal_becomes_friendly_error():
    events = collect(FakeAPI(stop_reason="refusal"))
    assert events[-1] == {"type": "error", "message": "Claude declined this brief. Try rewording the idea."}


def test_timing_check():
    good = [Shot(**shot(1, 5.0, "خمس كلمات هون بالزبط تمام")), Shot(**shot(2, 15.0, ""))]
    assert pipeline.timing_check(BRIEF, good) == ([], 20.0)
    bad = [Shot(**shot(1, 1.0, "كلمة " * 10)), Shot(**shot(2, 5.0, ""))]
    issues, total = pipeline.timing_check(BRIEF, bad)
    assert total == 6.0
    assert any("Shot 1" in i for i in issues) and any("Total is 6.0s" in i for i in issues)
