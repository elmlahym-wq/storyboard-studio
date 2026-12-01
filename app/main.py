"""FastAPI app: serves the UI, streams pipeline progress, and exports files."""
import asyncio
import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from app import exports, pipeline  # noqa: E402  (reads CLAUDE_* env after load_dotenv)
from app.schemas import Brief, Storyboard  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DEMO_FILE = ROOT / "examples" / "demo_storyboard.json"

app = FastAPI(title="Storyboard Studio", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


def has_credentials() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))


def get_client() -> anthropic.AsyncAnthropic:
    return anthropic.AsyncAnthropic()


def sse(events, request: Request | None = None) -> StreamingResponse:
    """Stream events as Server-Sent Events. If the browser disconnects (closed tab, Cancel),
    close the pipeline so no further stages run and no more credits are spent."""
    async def body():
        try:
            async for event in events:
                if request is not None and await request.is_disconnected():
                    break
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        finally:
            await events.aclose()
    return StreamingResponse(body(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/api/status")
def status():
    return {"live": has_credentials(), "model": pipeline.MODEL, "effort": pipeline.EFFORT}


@app.post("/api/generate")
def generate(brief: Brief, request: Request, client: anthropic.AsyncAnthropic = Depends(get_client)):
    if not has_credentials():
        raise HTTPException(503, "No Anthropic API key is configured on the server. Use the example, "
                                 "or set ANTHROPIC_API_KEY and restart.")
    return sse(pipeline.run(brief, client), request)


async def demo_events():
    """Replay the sample storyboard as if it were generated, so the UI can be explored without a key."""
    board = Storyboard.model_validate_json(DEMO_FILE.read_text(encoding="utf-8"))
    steps = [("concept", board.concept.model_dump()), ("script", board.script.model_dump()),
             ("storyboard", {"shots": [s.model_dump() for s in board.shots]}),
             ("review", {"issues_found": [], "fixes_applied": board.review_notes})]
    for stage, data in steps:
        yield {"type": "stage", "stage": stage, "status": "started"}
        await asyncio.sleep(0.5)
        yield {"type": "stage", "stage": stage, "status": "done", "data": data}
    yield {"type": "result", "storyboard": board.model_dump()}


@app.get("/api/demo")
def demo(request: Request):
    return sse(demo_events(), request)


@app.post("/api/export/srt", response_class=PlainTextResponse)
def export_srt(board: Storyboard):
    return PlainTextResponse(exports.to_srt(board), media_type="application/x-subrip; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="captions.srt"'})


@app.post("/api/export/prompts", response_class=PlainTextResponse)
def export_prompts(board: Storyboard):
    return PlainTextResponse(exports.to_prompt_sheet(board), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="shot-prompts.md"'})
