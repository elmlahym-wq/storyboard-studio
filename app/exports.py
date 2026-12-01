"""Turn a storyboard into files a crew can use: SRT captions and an AI-prompt sheet."""
from app.schemas import Storyboard


def _ts(seconds: float) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def to_srt(board: Storyboard) -> str:
    """One caption per shot that has voiceover, timed to the shot."""
    blocks, n = [], 0
    for shot in board.shots:
        text = shot.voiceover.strip()
        if not text:
            continue
        n += 1
        start, end = shot.start_seconds, shot.start_seconds + shot.duration_seconds
        blocks.append(f"{n}\n{_ts(start)} --> {_ts(end)}\n{text}\n")
    return "\n".join(blocks)


def to_prompt_sheet(board: Storyboard) -> str:
    """Markdown sheet with one AI-video prompt per shot, ready to paste."""
    lines = [f"# {board.script.title}", "",
             f"{board.total_seconds:.0f}s · {board.brief.platform} · {len(board.shots)} shots", ""]
    for s in board.shots:
        lines += [f"## Shot {s.number} · {s.start_seconds:.1f}s · {s.duration_seconds:.1f}s",
                  f"*{s.shot_type.replace('_', ' ')}, {s.camera_move.replace('_', ' ')}*", "",
                  s.ai_video_prompt, ""]
    return "\n".join(lines)
