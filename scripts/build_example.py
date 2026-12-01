"""Build examples/demo_storyboard.json from saved stage outputs in examples/claude_run/.

The four stage outputs were written by Claude (Opus 5.5) in a Claude Code session, following
this app's system prompt and schemas, because no API key was available. This script feeds
them to the real pipeline through a mock HTTP transport, so the app's own code does the rest:
schema validation, the code-measured timing report, start times and the final storyboard.

    python scripts/build_example.py
"""
import asyncio
import json
import sys
from pathlib import Path

import anthropic
import httpx2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import pipeline  # noqa: E402
from app.schemas import Brief, Storyboard  # noqa: E402

RUN = ROOT / "examples" / "claude_run"
STAGES = {"Stage 1": "1_concept.json", "Stage 2": "2_script.json",
          "Stage 3": "3_storyboard_draft.json", "Stage 4": "4_review.json"}
NOTE = ("Example written by Claude (Opus 5.5) in a Claude Code session, following this app's "
        "prompts and schemas, then assembled by the app's pipeline code. It was not produced "
        "through the app's own API call, because no API key was available.")


def handler(request: httpx2.Request) -> httpx2.Response:
    body = json.loads(request.content)
    prompt = body["messages"][0]["content"]
    name = next(f for key, f in STAGES.items() if key in prompt)
    text = (RUN / name).read_text(encoding="utf-8")
    return httpx2.Response(200, json={
        "id": "msg_replay", "type": "message", "role": "assistant", "model": body["model"],
        "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
    })


async def build() -> Storyboard:
    brief = Brief.model_validate_json((RUN / "brief.json").read_text(encoding="utf-8"))
    client = anthropic.AsyncAnthropic(api_key="replay-only", max_retries=0,
                                      http_client=anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handler)))
    events = [e async for e in pipeline.run(brief, client)]
    result = events[-1]
    if result["type"] != "result":
        raise SystemExit(f"Pipeline failed: {result}")
    board = Storyboard.model_validate(result["storyboard"])
    board.sample = True
    board.model = "claude-opus-5-5 (Claude Code session, replayed through the pipeline)"
    board.note = NOTE
    return board


async def main():
    board = await build()
    out = ROOT / "examples" / "demo_storyboard.json"
    out.write_text(board.model_dump_json(indent=2), encoding="utf-8")
    print(f"{out} · {len(board.shots)} shots · {board.total_seconds}s · notes: {board.review_notes}")


if __name__ == "__main__":
    asyncio.run(main())
