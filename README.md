# Storyboard Studio

[![Tests](https://github.com/elmlahym-wq/storyboard-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/elmlahym-wq/storyboard-studio/actions/workflows/ci.yml)

Turn a rough video idea into a production plan: three hook options, a timed voiceover script, a shot-by-shot storyboard with camera and sound notes, SRT captions, and a ready-to-paste prompt for every shot for AI video tools such as Seedance or Kling.

It is built on the Claude API (Python SDK) and supports Palestinian Arabic, Modern Standard Arabic and English.

![Storyboard Studio showing the bundled example storyboard](docs/screenshot.png)

*The screenshot shows the bundled example: a 30-second Reel in Palestinian Arabic for a free writing workshop. See [About the bundled example](#about-the-bundled-example) for how it was made.*

## What it does

A brief (idea, length, platform, language, audience, tone) goes through four Claude passes:

| Stage | Output |
| --- | --- |
| 1. Concept | Three different hooks, the strongest one chosen with a reason, a logline and the key message |
| 2. Script | Voiceover beats with on-screen text, timed to the requested length |
| 3. Storyboard | Numbered shots: duration, shot type, camera movement, visual, on-screen text, voiceover, sound effects, transition, AI-video prompt |
| 4. Review | Claude checks the draft against the rules, using timing measured in code, and returns a corrected shot list |

Progress streams to the browser after each stage. The result can be exported as SRT captions, a Markdown sheet of AI-video prompts, JSON, or printed as a PDF storyboard.

Music is off by default: the plan uses voice, sound effects and ambience only, unless "Allow music" is ticked.

## How it uses the Claude API

- **Structured outputs:** every stage returns JSON validated against a Pydantic model (`client.beta.messages.parse(output_format=...)`), so the app never parses free text.
- **Prompt caching:** the long directing guide is the same system prompt for all four stages and is sent with `cache_control`, so stages 2-4 read it from the cache.
- **Code-checked timing:** voiceover length per shot (about 2.2 words per second in Arabic, 2.5 in English) and the total duration are computed in Python and given to the review stage as facts.
- **Refusal handling:** server-side fallbacks are enabled, and `refusal`, `max_tokens`, authentication, rate-limit and connection errors become clear messages in the UI.
- **Model and effort:** `claude-opus-5-5` at effort `medium` by default, both configurable with environment variables.

## Run it

Requires Python 3.12.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
```

Put your key in `.env` as `ANTHROPIC_API_KEY`, then:

```bash
uvicorn app.main:app --port 8010
```

Open http://localhost:8010. Without a key the app runs in demo mode: **View example** shows the bundled example and the export buttons work on it.

| Variable | Default | Purpose |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | none | Required to generate storyboards |
| `CLAUDE_MODEL` | `claude-opus-5-5` | Model used for all four stages |
| `CLAUDE_EFFORT` | `medium` | `low`, `medium`, `high`, `xhigh` or `max` |

Each generation makes four API requests and uses your Anthropic credits. Keep the server local, or add authentication and rate limiting before exposing it publicly.

## About the bundled example

`examples/demo_storyboard.json` was made without an API key, and is labelled that way in the app:

1. Claude (Opus 5.5, the model this app uses) wrote the four stage outputs in a Claude Code session, following this app's system prompt and schemas. They are saved in [`examples/claude_run/`](examples/claude_run/), one file per stage, with the brief.
2. [`scripts/build_example.py`](scripts/build_example.py) feeds them to the real pipeline through a mock HTTP transport. The app's own code validates each stage against its schema, measures the timing for the review stage, and assembles the final storyboard.

In that run the code-measured timing was already correct, and the review stage still found three problems in the draft: two shots without on-screen text on a muted-first platform, one shot asking an AI video model for three actions at once, and a sound effect written in Arabic instead of English. It fixed all three.

What the example does not show is the app's own API call: that path is covered by the tests below, and a live run needs a key. A test checks that the committed example is exactly what the pipeline builds from the saved stage outputs.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

The tests run the real `anthropic` SDK against a mock HTTP transport, so they check the requests the app sends (model, schema, cache control, fallback header) and how it handles responses and refusals, without a network connection or an API key. GitHub Actions runs them on every push.

## Project structure

| Path | Responsibility |
| --- | --- |
| `app/schemas.py` | Brief, stage outputs and the final storyboard (Pydantic) |
| `app/prompts.py` | Cached system prompt and per-stage instructions |
| `app/pipeline.py` | The four-stage pipeline, timing checks and error handling |
| `app/exports.py` | SRT captions and the AI-prompt sheet |
| `app/main.py` | FastAPI routes: UI, streaming generation, demo, exports |
| `static/` | Browser UI (HTML, CSS, vanilla JavaScript) |
| `examples/claude_run/` | The brief and the four stage outputs behind the bundled example |
| `examples/demo_storyboard.json` | The bundled example used by demo mode |
| `scripts/build_example.py` | Rebuilds the example by replaying the stage outputs through the pipeline |
| `tests/` | Pipeline, API and example tests with a fake Anthropic API |

## Background

I built this after completing Anthropic's *Building with the Claude API* course, to apply structured outputs, prompt caching and error handling to my own video production work.
