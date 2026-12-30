"""BM25 keyword search over policy sections. No embeddings, no network."""
from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from app import config
from app.policy_loader import Section, load_sections

TOKEN_RE = re.compile(r"[a-z0-9]+")
ORDER_ID_TOKEN_RE = re.compile(r"\bord\b|\b\d{3,}\b", re.IGNORECASE)

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "if", "then", "so", "to", "of", "in", "on",
    "at", "by", "for", "from", "with", "as", "is", "are", "was", "were", "be", "been",
    "being", "am", "do", "does", "did", "has", "have", "had", "will", "would", "shall",
    "should", "can", "could", "may", "might", "must", "i", "me", "my", "mine", "we",
    "our", "you", "your", "it", "its", "this", "that", "these", "those", "there",
    "here", "what", "which", "who", "whom", "when", "where", "why", "how", "not",
    "no", "yes", "please", "thanks", "thank", "hi", "hello", "about", "into", "than",
    "also", "just", "very", "too", "any", "all", "some", "more", "most", "much",
    "many", "long", "get", "got", "give", "send", "tell", "know", "need", "want",
    "like", "still", "now", "today", "one", "two", "out", "up", "down", "over",
    "under", "again", "own", "same", "such", "only", "other", "off", "keep",
}


def stem(word: str) -> str:
    """Very small suffix stripper so 'covers' matches 'cover'."""
    w = word
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith("ss"):
        pass
    elif w.endswith("es") and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and len(w) > 3:
        w = w[:-1]
    if w.endswith("ing") and len(w) > 5:
        w = w[:-3]
    elif w.endswith("ed") and len(w) > 4:
        w = w[:-2]
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":
        w = w[:-1]
    return w


def tokenize(text: str) -> list[str]:
    """Lowercase words, stopwords removed, light stemming."""
    words = TOKEN_RE.findall(ORDER_ID_TOKEN_RE.sub(" ", text.lower()))
    return [stem(w) for w in words if w not in STOPWORDS and len(w) > 1]


class BM25Index:
    """Okapi BM25 with k1 = 1.5 and b = 0.75."""

    def __init__(self, sections: list[Section], k1: float = 1.5, b: float = 0.75) -> None:
        self.sections = sections
        self.k1 = k1
        self.b = b
        self.doc_tokens = [tokenize(f"{s.title} {s.heading} {s.body}") for s in sections]
        self.doc_len = [len(t) for t in self.doc_tokens]
        self.avg_len = sum(self.doc_len) / max(len(self.doc_len), 1)
        self.tf = [Counter(t) for t in self.doc_tokens]
        df: Counter[str] = Counter()
        for t in self.tf:
            df.update(t.keys())
        self.idf = {
            term: math.log(1 + (len(sections) - n + 0.5) / (n + 0.5)) for term, n in df.items()
        }

    def search(self, query: str, k: int = 4) -> list[tuple[float, Section]]:
        """Top k sections by BM25 score. Score 0 sections are dropped."""
        terms = tokenize(query)
        scored: list[tuple[float, Section]] = []
        for i, section in enumerate(self.sections):
            score = 0.0
            for term in terms:
                freq = self.tf[i].get(term, 0)
                if freq == 0:
                    continue
                denom = freq + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avg_len)
                score += self.idf.get(term, 0.0) * freq * (self.k1 + 1) / denom
            if score > 0:
                scored.append((score, section))
        scored.sort(key=lambda item: item[0], reverse=True)
        return scored[:k]


@lru_cache(maxsize=8)
def _index(directory: str) -> BM25Index:
    return BM25Index(load_sections(Path(directory)))


def retrieve(query: str, k: int = 4, directory: Path | None = None) -> list[tuple[float, Section]]:
    """Search the policy index built from the policy folder."""
    return _index(str(directory or config.POLICY_DIR)).search(query, k)


def content_terms(query: str) -> set[str]:
    """Query terms that matter for coverage checks."""
    return set(tokenize(query))


def coverage(query: str, sections: list[Section]) -> float:
    """Share of query terms that appear in the given sections."""
    terms = content_terms(query)
    if not terms:
        return 0.0
    found: set[str] = set()
    for s in sections:
        found.update(tokenize(f"{s.title} {s.heading} {s.body}"))
    return len(terms & found) / len(terms)
