"""Experiment 2: does the right page come back? Recall@1 and @5 of the question's source page.

Arms (each with the full question, with only the row key as the query (what an agent would type), and with the
key's punctuation replaced by spaces (Confluence's search rejects some keys, e.g. "kafka.server:type=..." gives HTTP
500)):
  native_*   Confluence's own search (CQL siteSearch, live REST API, same 1,436-page scope)
  md_*       BM25 over heading-aware Markdown chunks (this repo's converter)
  text_*     BM25 over fixed windows of the rendered page's plain text

    python3 scripts/retrieval.py data/pages.jsonl data/questions.jsonl > reports/retrieval.json
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from confluence_ai.bm25 import BM25  # noqa: E402
from confluence_ai.chunk import markdown_chunks, text_chunks  # noqa: E402
from confluence_ai.client import Confluence  # noqa: E402
from confluence_ai.convert import text_of_html, to_markdown  # noqa: E402

SCOPE = 'space=KAFKA and type=page and title ~ "KIP"'


def cql_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main() -> int:
    pages = [json.loads(l) for l in open(sys.argv[1])]
    qs = [json.loads(l) for l in open(sys.argv[2])]
    md = BM25([(p["id"], c) for p in pages for c in markdown_chunks(to_markdown(p["storage"]), p["title"])])
    tx = BM25([(p["id"], c) for p in pages for c in text_chunks(text_of_html(p["view"]), p["title"])])
    conf = Confluence("https://cwiki.apache.org/confluence")
    arms = {}
    rows = []
    for q in qs:
        r = dict(qid=q["qid"])
        clean = re.sub(r"[^0-9A-Za-z]+", " ", q["key"]).strip()   # what an agent tries after a syntax error
        for qname, query in (("question", q["question"]), ("key", q["key"]), ("key_clean", clean)):
            try:
                d = conf.search(f"{SCOPE} and siteSearch ~ {cql_str(query)}", limit=5)
                r[f"native_{qname}"] = [x["id"] for x in d.get("results", [])]
            except Exception as e:   # a query the server refuses counts as nothing found
                r[f"native_{qname}"] = []
                r[f"native_{qname}_error"] = str(e)[:120]
            r[f"md_{qname}"] = md.pages(query, 5)
            r[f"text_{qname}"] = tx.pages(query, 5)
        for k, v in list(r.items()):
            if isinstance(v, list):
                arms.setdefault(k, [0, 0, 0])
                arms[k][0] += v[:1] == [q["page_id"]]
                arms[k][1] += q["page_id"] in v
                arms[k][2] += 1
        rows.append(dict(r, page_id=q["page_id"]))
    Path("reports/retrieval_rows.jsonl").write_text("\n".join(json.dumps(x) for x in rows) + "\n")
    print(json.dumps({k: dict(recall_at_1=round(a / n, 4), recall_at_5=round(b / n, 4), n=n)
                      for k, (a, b, n) in sorted(arms.items())}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
