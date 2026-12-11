"""Questions with known answers, built from page tables by a template (no model writes or grades them).

For a table whose first row is a header: pick a row whose first cell (the key) is unique in the table and occurs in
exactly one page of the corpus, and a column other than the first; the answer is that cell's text.
  "In the Apache Kafka wiki, what is the value in the column "<header>" for "<key>"?"
The page title is not given (retrieval must find the page). At most one question per page; fixed seed.

    python3 scripts/questions.py data/pages.jsonl > data/questions.jsonl
"""

import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from confluence_ai.convert import Node, parse, text_of_html  # noqa: E402

BAD = {"", "-", "n/a", "na", "none", "tbd", "yes", "no", "true", "false", "null", "?", "x"}


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def tables(root: Node):
    stack = [root]
    while stack:
        n = stack.pop()
        for k in n.kids:
            if isinstance(k, Node):
                if k.tag == "table":
                    yield k
                stack.append(k)


def rows_of(t: Node) -> list[list[tuple[str, str]]]:
    out = []
    stack = [t]
    while stack:
        n = stack.pop(0)
        for k in n.kids:
            if isinstance(k, Node):
                if k.tag == "tr":
                    out.append([(c.tag, fold(c.text())) for c in k.kids if isinstance(c, Node) and c.tag in ("td", "th")])
                elif k.tag != "table":
                    stack.append(k)
    return out


def main() -> int:
    pages = [json.loads(l) for l in open(sys.argv[1])]
    corpus = [text_of_html(p["view"]).lower() for p in pages]
    rng = random.Random(20261211)
    out = []
    for i, p in enumerate(pages):
        cands = []
        for t in tables(parse(p["storage"])):
            rows = rows_of(t)
            if len(rows) < 3 or not all(tag == "th" for tag, _ in rows[0]):
                continue
            head = [h for _, h in rows[0]]
            keys = [r[0][1] for r in rows[1:] if r]
            for r in rows[1:]:
                if len(r) != len(head) or len(r) < 2:
                    continue
                key = r[0][1]
                if not (3 <= len(key) <= 60) or keys.count(key) != 1 or key.lower() in BAD:
                    continue
                if sum(key.lower() in c for c in corpus) != 1:
                    continue
                for j in range(1, len(r)):
                    ans, col = r[j][1], head[j]
                    if 2 <= len(ans) <= 60 and ans.lower() not in BAD and ans != key and 2 <= len(col) <= 40:
                        cands.append((key, col, ans))
        if cands:
            key, col, ans = rng.choice(cands)
            out.append(dict(qid=f"q{len(out):03d}", page_id=p["id"], title=p["title"], key=key, column=col, answer=ans,
                            question=f'In the Apache Kafka wiki, what is the value in the column "{col}" for "{key}"?'))
    for q in out:
        print(json.dumps(q))
    print(len(out), "questions from", len(pages), "pages", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
