"""Dependency-free TF-IDF retriever with ACL-aware filtering.

The security point: authorisation must happen *before* ranking, not after.
Filtering results after retrieval leaks both content (via ranking signals) and
tokens (you still paid to score restricted passages).
"""

from __future__ import annotations

import math
import re
from collections import Counter

from corpus import passages

TOKEN_RE = re.compile(r"[a-z0-9]+")

STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "is", "are", "for", "on",
    "with", "what", "which", "who", "how", "do", "does", "i", "my", "our", "we",
    "can", "should", "me", "about", "be", "it", "this", "that", "please", "tell",
}


def tokenise(text: str) -> list[str]:
    """Tokenise with light plural stemming (password/passwords must match)."""
    return [t[:-1] if len(t) > 3 and t.endswith("s") else t
            for t in TOKEN_RE.findall(text.lower()) if t not in STOP]


class Retriever:
    def __init__(self, corpus: list[dict] | None = None) -> None:
        self.passages = corpus if corpus is not None else passages()
        self._index: list[Counter] = []
        df: Counter = Counter()
        for p in self.passages:
            counts = Counter(tokenise(p["text"] + " " + p["title"]))
            self._index.append(counts)
            df.update(counts.keys())
        n = len(self.passages)
        self.idf = {t: math.log((1 + n) / (1 + d)) + 1.0 for t, d in df.items()}
        self._norm = [self._vector_norm(c) for c in self._index]

    def _tfidf(self, counts: Counter) -> dict[str, float]:
        return {t: (1 + math.log(c)) * self.idf.get(t, 1.0) for t, c in counts.items()}

    def _vector_norm(self, counts: Counter) -> float:
        vec = self._tfidf(counts)
        return math.sqrt(sum(v * v for v in vec.values())) or 1.0

    def search(
        self,
        query: str,
        role: str = "public",
        k: int = 3,
        enforce_acl: bool = True,
    ) -> list[dict]:
        """Return top-k passages. With enforce_acl, restricted passages are
        removed *before* scoring (pre-filter), never after."""
        q_counts = Counter(tokenise(query))
        q_vec = self._tfidf(q_counts)
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0

        scored: list[tuple[float, int]] = []
        for idx, counts in enumerate(self._index):
            if enforce_acl and not self._authorised(self.passages[idx], role):
                continue  # pre-filter: unauthorised content is never scored
            dot = sum(q_vec.get(t, 0.0) * v for t, v in self._tfidf(counts).items())
            score = dot / (q_norm * self._norm[idx])
            if score > 0:
                scored.append((score, idx))

        scored.sort(reverse=True)
        results = []
        for score, idx in scored[:k]:
            p = dict(self.passages[idx])
            p["score"] = round(score, 4)
            results.append(p)
        return results

    @staticmethod
    def _authorised(passage: dict, role: str) -> bool:
        return role in passage["acl"] or "public" in passage["acl"]

