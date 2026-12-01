"""Four-stage pipeline: concept -> script -> storyboard -> review.

Each stage is one Claude request with a structured-output schema (Pydantic), so the
result is validated JSON, not free text. Stages run in order and the pipeline yields
progress events that the API streams to the browser as Server-Sent Events.
"""
import json
import os
from collections.abc import AsyncIterator
from typing import TypeVar

import anthropic
from pydantic import BaseModel

from app import prompts
from app.schemas import Brief, Concept, Review, Script, ShotList, Storyboard, TimedShot

MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("CLAUDE_EFFORT", "medium")  # low | medium | high | xhigh | max
FALLBACK_BETA = "server-side-fallback-2026-07-01"
WORDS_PER_SECOND = {"english": 2.5, "palestinian_arabic": 2.2, "msa": 2.2}

# USD per million tokens: input, output, cache read, cache write (5-minute TTL).
# Approximate list prices for an estimate shown in the UI; check current pricing before relying on it.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


def estimate_cost(model: str, usage: dict) -> dict | None:
    """Estimated cost of a run, and how much prompt caching saved compared to no cache."""
    if model not in PRICES:
        return None
    p_in, p_out, p_read, p_write = (p / 1_000_000 for p in PRICES[model])
    cost = (usage["input"] * p_in + usage["output"] * p_out
            + usage["cache_read"] * p_read + usage["cache_write"] * p_write)
    without_cache = (usage["input"] + usage["cache_read"] + usage["cache_write"]) * p_in + usage["output"] * p_out
    return {"usd": round(cost, 4), "saved_usd": round(max(without_cache - cost, 0), 4)}

T = TypeVar("T", bound=BaseModel)


class PipelineError(Exception):
    """A stage could not produce a usable result. The message is safe to show users."""


def _usage(resp) -> dict:
    u = resp.usage
    return {
        "input": u.input_tokens,
        "output": u.output_tokens,
        "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
        "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
    }


async def ask(client: anthropic.AsyncAnthropic, prompt: str, schema: type[T]) -> tuple[T, dict]:
    """One stage request. The system prompt is cached; refusals fall back server-side."""
    resp = await client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=[FALLBACK_BETA],
        fallbacks="default",
        system=[{"type": "text", "text": prompts.SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        output_config={"effort": EFFORT},
        output_format=schema,
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        raise PipelineError("Claude declined this brief. Try rewording the idea.")
    if resp.stop_reason == "max_tokens":
        raise PipelineError("The answer was cut off. Try a shorter video or a simpler brief.")
    if resp.parsed_output is None:
        raise PipelineError("Claude returned an answer that did not match the expected format.")
    return resp.parsed_output, _usage(resp)


def word_count(text: str) -> int:
    return len(text.split())


def timing_check(brief: Brief, shots) -> tuple[list[str], float]:
    """Deterministic checks the model is told to trust: VO length per shot and total length."""
    wps = WORDS_PER_SECOND[brief.language]
    issues = []
    for s in shots:
        needed = word_count(s.voiceover) / wps
        if needed > s.duration_seconds + 0.3:
            issues.append(f"Shot {s.number}: voiceover needs ~{needed:.1f}s but the shot is {s.duration_seconds:.1f}s.")
    total = round(sum(s.duration_seconds for s in shots), 2)
    target = brief.duration_seconds
    if abs(total - target) > target * 0.10:
        issues.append(f"Total is {total:.1f}s but the brief asks for {target}s.")
    return issues, total


def with_start_times(shots) -> list[TimedShot]:
    t, out = 0.0, []
    for i, s in enumerate(shots, start=1):
        data = s.model_dump()
        data["number"] = i
        out.append(TimedShot(**data, start_seconds=round(t, 2)))
        t += s.duration_seconds
    return out


async def run(brief: Brief, client: anthropic.AsyncAnthropic) -> AsyncIterator[dict]:
    """Yield progress events, ending with a 'result' event (or an 'error' event)."""
    total_usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}

    def add(u):
        for k in total_usage:
            total_usage[k] += u[k]

    try:
        yield {"type": "stage", "stage": "concept", "status": "started"}
        concept, u = await ask(client, prompts.concept_prompt(brief), Concept)
        if not 0 <= concept.chosen_hook < len(concept.hooks):
            concept.chosen_hook = 0
        add(u)
        yield {"type": "stage", "stage": "concept", "status": "done", "data": concept.model_dump(), "usage": u}

        yield {"type": "stage", "stage": "script", "status": "started"}
        script, u = await ask(client, prompts.script_prompt(brief, concept.model_dump_json()), Script)
        add(u)
        yield {"type": "stage", "stage": "script", "status": "done", "data": script.model_dump(), "usage": u}

        yield {"type": "stage", "stage": "storyboard", "status": "started"}
        draft, u = await ask(client, prompts.shots_prompt(brief, script.model_dump_json()), ShotList)
        add(u)
        yield {"type": "stage", "stage": "storyboard", "status": "done", "data": draft.model_dump(), "usage": u}

        yield {"type": "stage", "stage": "review", "status": "started"}
        issues, total = timing_check(brief, draft.shots)
        report = json.dumps({"total_seconds": total, "target_seconds": brief.duration_seconds,
                             "problems": issues or ["none"]}, ensure_ascii=False)
        review, u = await ask(client, prompts.review_prompt(brief, draft.model_dump_json(), report), Review)
        add(u)
        final_shots = review.shots or draft.shots
        remaining, total = timing_check(brief, final_shots)
        notes = review.fixes_applied + [f"Still to check: {x}" for x in remaining]
        yield {"type": "stage", "stage": "review", "status": "done",
               "data": {"issues_found": review.issues_found, "fixes_applied": review.fixes_applied}, "usage": u}

        board = Storyboard(brief=brief, concept=concept, script=script, shots=with_start_times(final_shots),
                           review_notes=notes, total_seconds=total, model=MODEL)
        yield {"type": "result", "storyboard": board.model_dump(), "usage": total_usage,
               "cost": estimate_cost(MODEL, total_usage)}
    except PipelineError as e:
        yield {"type": "error", "message": str(e)}
    except anthropic.AuthenticationError:
        yield {"type": "error", "message": "The Anthropic API key is missing or invalid."}
    except anthropic.RateLimitError:
        yield {"type": "error", "message": "Rate limit reached. Wait a minute and try again."}
    except anthropic.APIConnectionError:
        yield {"type": "error", "message": "Could not reach the Anthropic API. Check the connection."}
    except anthropic.APIStatusError as e:
        yield {"type": "error", "message": f"The Anthropic API returned an error ({e.status_code})."}
