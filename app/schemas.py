"""Data models for the brief, each pipeline stage, and the final storyboard.

Every model that Claude fills is passed to the API as a structured-output schema,
so `extra="forbid"` (additionalProperties: false) is set on all of them.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Platform = Literal["instagram_reel", "tiktok", "youtube_short", "youtube", "linkedin"]
Language = Literal["palestinian_arabic", "msa", "english"]
ShotType = Literal["extreme_wide", "wide", "medium", "close_up", "extreme_close_up",
                   "over_the_shoulder", "pov", "top_down", "screen_capture", "motion_graphic"]
CameraMove = Literal["static", "pan", "tilt", "push_in", "pull_out", "tracking",
                     "handheld", "orbit", "crane", "whip"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Brief(Strict):
    """What the user asks for. Not sent as a schema to Claude."""
    idea: str = Field(min_length=10, max_length=2000)
    duration_seconds: int = Field(ge=10, le=180)
    platform: Platform = "instagram_reel"
    language: Language = "palestinian_arabic"
    audience: str = Field(default="", max_length=300)
    tone: str = Field(default="", max_length=200)
    allow_music: bool = False


# ---- Stage 1: concept -------------------------------------------------------
class Hook(Strict):
    title: str
    opening_line: str
    why_it_works: str


class Concept(Strict):
    hooks: list[Hook]
    chosen_hook: int  # 0-based index into hooks
    reason: str
    logline: str
    key_message: str


# ---- Stage 2: script --------------------------------------------------------
class ScriptBeat(Strict):
    beat: str
    voiceover: str
    on_screen_text: str
    seconds: float


class Script(Strict):
    title: str
    beats: list[ScriptBeat]
    call_to_action: str


# ---- Stage 3 / 4: shots -----------------------------------------------------
class Shot(Strict):
    number: int
    duration_seconds: float
    shot_type: ShotType
    camera_move: CameraMove
    visual: str
    on_screen_text: str
    voiceover: str
    sfx: list[str]
    transition: str
    ai_video_prompt: str  # English prompt for an AI video model (Seedance, Kling...)


class ShotList(Strict):
    shots: list[Shot]


class Review(Strict):
    issues_found: list[str]
    fixes_applied: list[str]
    shots: list[Shot]  # the corrected shot list


# ---- Final result -----------------------------------------------------------
class TimedShot(Shot):
    start_seconds: float


class Storyboard(Strict):
    brief: Brief
    concept: Concept
    script: Script
    shots: list[TimedShot]
    review_notes: list[str]
    total_seconds: float
    model: str
    sample: bool = False  # True for the bundled example shown in demo mode
    note: str = ""  # shown above a bundled example: where it came from
