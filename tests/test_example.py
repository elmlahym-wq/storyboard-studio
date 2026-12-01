import asyncio
from pathlib import Path

from app.pipeline import timing_check
from app.schemas import Storyboard
from scripts.build_example import build

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "demo_storyboard.json"


def test_committed_example_matches_pipeline_output():
    """The bundled example must be exactly what the pipeline builds from the saved stage outputs."""
    committed = Storyboard.model_validate_json(EXAMPLE.read_text(encoding="utf-8"))
    assert asyncio.run(build()) == committed


def test_example_is_labelled_and_passes_timing():
    board = Storyboard.model_validate_json(EXAMPLE.read_text(encoding="utf-8"))
    assert board.sample and board.note.startswith("Example generated with Claude Opus 5.5")
    assert timing_check(board.brief, board.shots) == ([], 30.0)
    assert all("music" not in (s.visual + " ".join(s.sfx) + s.ai_video_prompt).lower() for s in board.shots)
