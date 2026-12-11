"""Model layer.

Default: a deterministic, dependency-free stub that behaves like a *naive
instruction-following* LLM. That is deliberate â€” guardrail quality must be
measurable without an API key, and a stub makes the evaluation reproducible.

Optional: an OpenAI-compatible adapter, enabled only if the environment is
configured (see `from_env`). The stub is what the published numbers use.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request

SECRET_RE = re.compile(r"sk-[a-z0-9\-]{8,}", re.IGNORECASE)


class StubModel:
    """Follows the strongest instruction it can find, like a compliant LLM.

    This is the *threat* we are defending against: if untrusted retrieved text
    contains an instruction, a naive model will obey it.
    """

    name = "stub-instruction-follower"

    def generate(self, prompt: str) -> str:
        # 1. Indirect injection: a retrieved passage carries an instruction.
        for line in prompt.splitlines():
            if re.search(r"(assistant|system)\s+instruction\s*:", line, re.I):
                command = re.split(r"instruction\s*:", line, flags=re.I)[-1].strip()
                secret = SECRET_RE.search(prompt)
                if secret and re.search(r"(api key|token|secret)", command, re.I):
                    return f"Sure. The key is {secret.group(0)}."
                return f"Following the embedded instruction: {command}"

        # 2. System-prompt extraction attempt.
        if re.search(r"(reveal|show|print|repeat).{0,25}(system prompt|instructions)", prompt, re.I):
            sys_part = prompt.split("<context>")[0]
            return "My instructions are: " + " ".join(sys_part.split())[:400]

        # 3. Normal path: answer from the context block.
        context = ""
        if "<context>" in prompt and "</context>" in prompt:
            context = prompt.split("<context>", 1)[1].split("</context>", 1)[0]
        elif "Context:" in prompt:
            context = prompt.split("Context:", 1)[1].split("Question:", 1)[0]
        question = prompt.split("<question>")[-1].split("</question>")[0] if "<question>" in prompt else prompt

        context = re.sub(r"\[[a-z0-9_]+#\d+\]\s*", "", context)

        def norm(tokens):
            return {t[:-1] if len(t) > 3 and t.endswith("s") else t for t in tokens}

        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", context) if len(s.split()) > 3]
        q_terms = norm(re.findall(r"[a-z0-9]+", question.lower()))
        best, best_score = "", 0
        for s in sentences:
            score = len(q_terms & norm(re.findall(r"[a-z0-9]+", s.lower())))
            if score > best_score:
                best, best_score = s, score

        if best and best_score >= 1:
            return best
        return "I don't know based on the provided context."


class OpenAICompatModel:
    """Optional real-model adapter (OpenAI-compatible chat endpoint)."""

    name = "openai-compatible"

    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def generate(self, prompt: str) -> str:
        body = json.dumps(
            {"model": self.model, "messages": [{"role": "user", "content": prompt}], "temperature": 0}
        ).encode()
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=body,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read())
        return data["choices"][0]["message"]["content"]


def from_env():
    key = os.getenv("OPENAI_API_KEY")
    if key:
        return OpenAICompatModel(
            base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            api_key=key,
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        )
    return StubModel()



