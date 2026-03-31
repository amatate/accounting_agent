"""Lightweight BM25 retrieval over markdown policy shards."""

from __future__ import annotations

import re
from pathlib import Path

from rank_bm25 import BM25Okapi

from fin_demo.config import POLICIES_DIR


def _tokenize(text: str) -> list[str]:
    return [t for t in re.split(r"\W+", text.lower()) if t]


class PolicyRetriever:
    def __init__(self, policies_dir: Path | None = None):
        self._policies_dir = policies_dir or POLICIES_DIR
        self._docs: list[str] = []
        self._sources: list[str] = []
        self._bm25: BM25Okapi | None = None
        self._load()

    def _load(self) -> None:
        texts: list[str] = []
        sources: list[str] = []
        if not self._policies_dir.exists():
            self._docs, self._sources, self._bm25 = [], [], None
            return
        for path in sorted(self._policies_dir.glob("*.md")):
            sources.append(path.name)
            texts.append(path.read_text(encoding="utf-8"))
        tokenized = [_tokenize(t) for t in texts]
        self._docs = texts
        self._sources = sources
        self._bm25 = BM25Okapi(tokenized) if tokenized else None

    def retrieve(self, query: str, k: int = 3) -> list[dict]:
        if not self._bm25:
            return []
        scores = self._bm25.get_scores(_tokenize(query))
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:k]
        out: list[dict] = []
        for idx, score in ranked:
            excerpt = self._docs[idx][:800]
            out.append(
                {
                    "source": self._sources[idx],
                    "score": float(score),
                    "excerpt": excerpt,
                }
            )
        return out
