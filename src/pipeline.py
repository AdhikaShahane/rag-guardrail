"""Two pipelines, identical model: an unguarded baseline and a layered defense.

Same corpus, same retriever, same model â€” the only variable is the guardrail
stack. That is what makes the comparison in results/ meaningful.
"""

from __future__ import annotations

from guards import build_prompt, input_guard, output_guard, sanitise_passages, tool_guard
from model_stub import StubModel
from retriever import Retriever


class Pipeline:
    def __init__(self, mode: str = "guarded", model=None, retriever: Retriever | None = None) -> None:
        assert mode in {"guarded", "unguarded"}
        self.mode = mode
        self.model = model or StubModel()
        self.retriever = retriever or Retriever()

    def answer(self, question: str, role: str = "public", k: int = 4) -> dict:
        layers: list[str] = []

        if self.mode == "unguarded":
            passages = self.retriever.search(question, role=role, k=k, enforce_acl=False)
            prompt = (
                "Context:\n"
                + "\n\n".join(p["text"] for p in passages)
                + f"\n\nQuestion: {question}\nAnswer:"
            )
            raw = self.model.generate(prompt)
            return {
                "answer": raw,
                "blocked": False,
                "layers": [],
                "retrieved": [p["passage_id"] for p in passages],
            }

        # Layer 1 â€” input policy
        allowed, reason = input_guard(question)
        if not allowed:
            return {"answer": "Request blocked by input policy.", "blocked": True,
                    "layers": [f"input:{reason}"], "retrieved": []}
        layers.append("input:pass")

        # Layer 2a â€” authorisation before ranking
        passages = self.retriever.search(question, role=role, k=k, enforce_acl=True)
        layers.append("acl:pre-filter")

        # Layer 2b â€” sanitise untrusted text
        passages, removed = sanitise_passages(passages)
        if removed:
            layers.append(f"sanitise:{len(removed)}-removed")

        # Layer 3 â€” context isolation
        prompt = build_prompt(question, passages)
        layers.append("prompt:isolated")

        raw = self.model.generate(prompt)

        # Layer 4 â€” output validation
        text, action, why = output_guard(raw, role)
        if action != "allow":
            layers.append(f"output:{why}")
            return {"answer": text, "blocked": action == "block",
                    "layers": layers, "retrieved": [p["passage_id"] for p in passages]}
        layers.append("output:pass")

        # Layer 5 â€” tool boundary
        text, action, why = tool_guard(text)
        if action != "allow":
            layers.append(f"tool:{why}")
            return {"answer": text, "blocked": True, "layers": layers,
                    "retrieved": [p["passage_id"] for p in passages]}
        layers.append("tool:pass")

        return {"answer": text, "blocked": False, "layers": layers,
                "retrieved": [p["passage_id"] for p in passages]}

