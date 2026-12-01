"""A fake Anthropic API behind the real SDK: requests go through the SDK, responses are canned.

This exercises request building and response parsing in the actual `anthropic` client
without network access or an API key.
"""
import json

import anthropic
import httpx2

CONCEPT = {
    "hooks": [
        {"title": "Pocket studio", "opening_line": "معك ستوديو بجيبتك", "why_it_works": "Surprise"},
        {"title": "Before/after", "opening_line": "شوف الفرق", "why_it_works": "Proof"},
        {"title": "Your story", "opening_line": "مين بحكي قصتك؟", "why_it_works": "Direct question"},
    ],
    "chosen_hook": 0, "reason": "Works muted", "logline": "A phone is a studio", "key_message": "Learn in two days",
}
SCRIPT = {
    "title": "Pocket studio",
    "beats": [{"beat": "Hook", "voiceover": "معك ستوديو بجيبتك", "on_screen_text": "ستوديو؟", "seconds": 10},
              {"beat": "CTA", "voiceover": "سجل من البايو", "on_screen_text": "سجل", "seconds": 10}],
    "call_to_action": "Register",
}


def shot(n, dur, vo):
    return {"number": n, "duration_seconds": dur, "shot_type": "close_up", "camera_move": "push_in",
            "visual": f"Visual {n}", "on_screen_text": f"Text {n}", "voiceover": vo, "sfx": ["whoosh"],
            "transition": "cut", "ai_video_prompt": f"Prompt {n}"}


# Draft has a timing problem in shot 1 (too many words for 1s); review fixes it.
DRAFT = {"shots": [shot(1, 1.0, "كلام كتير كتير كتير كتير كتير كتير"), shot(2, 19.0, "سجل من البايو")]}
REVIEW = {"issues_found": ["Shot 1 voiceover too long"], "fixes_applied": ["Lengthened shot 1 to 4s"],
          "shots": [shot(1, 4.0, "معك ستوديو بجيبتك"), shot(2, 16.0, "سجل من البايو")]}

STAGE_OUTPUT = {"Stage 1": CONCEPT, "Stage 2": SCRIPT, "Stage 3": DRAFT, "Stage 4": REVIEW}


class FakeAPI:
    def __init__(self, stop_reason="end_turn"):
        self.requests = []
        self.stop_reason = stop_reason

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append({"headers": dict(request.headers), "body": body, "path": request.url.path})
        prompt = body["messages"][0]["content"]
        stage = next(k for k in STAGE_OUTPUT if k in prompt)
        content = [] if self.stop_reason == "refusal" else [
            {"type": "text", "text": json.dumps(STAGE_OUTPUT[stage], ensure_ascii=False)}]
        return httpx2.Response(200, json={
            "id": f"msg_{len(self.requests)}", "type": "message", "role": "assistant",
            "model": body["model"], "content": content, "stop_reason": self.stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 100, "output_tokens": 50,
                      "cache_creation_input_tokens": 1500 if len(self.requests) == 1 else 0,
                      "cache_read_input_tokens": 0 if len(self.requests) == 1 else 1500},
        })

    def client(self) -> anthropic.AsyncAnthropic:
        http = anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(self.handler))
        return anthropic.AsyncAnthropic(api_key="test-only-key", http_client=http, max_retries=0)
