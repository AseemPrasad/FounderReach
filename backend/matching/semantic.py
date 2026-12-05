"""Lightweight, zero-API supplementary semantic similarity using pure-Python TF-IDF cosine.

No paid embedding API and no vector database required. Used strictly as a supplementary
signal alongside the primary deterministic weighted matching engine.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with",
    "by", "from", "as", "is", "was", "are", "were", "be", "been", "being", "have",
    "has", "had", "do", "does", "did", "will", "would", "could", "should", "may",
    "might", "can", "this", "that", "these", "those", "it", "its", "their", "our",
    "your", "we", "they", "he", "she", "i", "my", "me", "us", "you", "into", "over",
    "across", "using", "used", "use", "built", "build", "building", "work", "working",
    "worked", "company", "startup", "startups", "founder", "cofounder", "ceo", "cto",
    "india", "indian", "unknown", "previously", "formerly", "based", "leading", "help",
    "helps", "helping", "platform", "solution", "solutions", "system", "systems",
    "team", "teams", "experience", "years", "year", "new", "more", "most", "also",
}

TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9+#.-]{1,30}")


@dataclass(frozen=True)
class SemanticSimilarityResult:
    score: float  # 0.0 to 1.0
    method: str
    shared_terms: list[str]


def tokenize(text: str | None) -> list[str]:
    """Tokenize text into normalized unigrams and informative bigrams."""
    if not text:
        return []
    raw_tokens = TOKEN_RE.findall(text.lower())
    unigrams = [
        t.strip(".-")
        for t in raw_tokens
        if len(t.strip(".-")) >= 2 and t.strip(".-") not in STOPWORDS and not t.isdigit()
    ]
    bigrams = [f"{unigrams[i]} {unigrams[i + 1]}" for i in range(len(unigrams) - 1)]
    return unigrams + bigrams


class TfidfSemanticIndex:
    """Fast in-memory TF-IDF cosine scorer over the startup/founder corpus."""

    def __init__(self, corpus_texts: list[str]) -> None:
        self._doc_count = max(len(corpus_texts), 1)
        df: Counter[str] = Counter()
        for text in corpus_texts:
            unique_terms = set(tokenize(text))
            for term in unique_terms:
                df[term] += 1
        self._idf: dict[str, float] = {
            term: math.log((self._doc_count + 1.0) / (count + 1.0)) + 1.0
            for term, count in df.items()
        }

    def _vector(self, text: str) -> dict[str, float]:
        tokens = tokenize(text)
        if not tokens:
            return {}
        tf = Counter(tokens)
        total = float(len(tokens))
        vec: dict[str, float] = {}
        for term, cnt in tf.items():
            idf = self._idf.get(term, math.log(self._doc_count + 1.0) + 1.0)
            vec[term] = (cnt / total) * idf
        return vec

    def similarity(self, query_text: str, doc_text: str) -> SemanticSimilarityResult:
        """Compute TF-IDF cosine similarity and top contributing shared terms."""
        q_vec = self._vector(query_text)
        d_vec = self._vector(doc_text)
        if not q_vec or not d_vec:
            return SemanticSimilarityResult(
                score=0.0,
                method="tfidf_cosine_fallback",
                shared_terms=[],
            )

        q_norm = math.sqrt(sum(v * v for v in q_vec.values()))
        d_norm = math.sqrt(sum(v * v for v in d_vec.values()))
        if q_norm == 0.0 or d_norm == 0.0:
            return SemanticSimilarityResult(
                score=0.0,
                method="tfidf_cosine_fallback",
                shared_terms=[],
            )

        contributions: list[tuple[float, str]] = []
        dot = 0.0
        for term, q_val in q_vec.items():
            d_val = d_vec.get(term)
            if d_val is not None:
                prod = q_val * d_val
                dot += prod
                contributions.append((prod, term))

        cosine = max(0.0, min(1.0, dot / (q_norm * d_norm)))
        contributions.sort(reverse=True)
        # Keep top distinctive unigram/bigram shared terms (deduping redundant substrings)
        shared: list[str] = []
        for _, term in contributions:
            if len(shared) >= 6:
                break
            if any(term in existing or existing in term for existing in shared):
                continue
            shared.append(term)

        return SemanticSimilarityResult(
            score=round(cosine, 4),
            method="tfidf_cosine_fallback",
            shared_terms=shared,
        )
