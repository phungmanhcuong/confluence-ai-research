"""BM25 (Okapi, k1 = 1.2, b = 0.75) over chunks; pages ranked by their best chunk. Stdlib only."""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

STOP = set("a an and are as at be by for from has have in is it its of on or that the this to was were what which "
           "with value column apache kafka wiki".split())


def tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP]


class BM25:
    def __init__(self, docs: list[tuple[str, str]], k1: float = 1.2, b: float = 0.75):
        """docs: (page_id, chunk text)."""
        self.ids = [d[0] for d in docs]
        self.texts = [d[1] for d in docs]
        self.tf = [Counter(tokens(t)) for _, t in docs]
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(1, len(self.len))
        df = Counter(w for c in self.tf for w in c)
        n = len(docs)
        self.idf = {w: math.log(1 + (n - f + 0.5) / (f + 0.5)) for w, f in df.items()}
        self.post = defaultdict(list)
        for i, c in enumerate(self.tf):
            for w in c:
                self.post[w].append(i)
        self.k1, self.b = k1, b

    def chunks(self, query: str, k: int = 10) -> list[tuple[float, int]]:
        score: dict[int, float] = defaultdict(float)
        for w in set(tokens(query)):
            idf = self.idf.get(w)
            if idf is None:
                continue
            for i in self.post[w]:
                f = self.tf[i][w]
                score[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return sorted(((s, i) for i, s in score.items()), reverse=True)[:k]

    def pages(self, query: str, k: int = 5) -> list[str]:
        out: list[str] = []
        for _, i in self.chunks(query, k * 20):
            if self.ids[i] not in out:
                out.append(self.ids[i])
            if len(out) == k:
                break
        return out
