"""Fetch a corpus of Confluence pages (storage + rendered view HTML) to data/pages.jsonl.

    python3 scripts/fetch.py --base https://cwiki.apache.org/confluence \
        --cql 'space=KAFKA and type=page and title ~ "KIP"' --most 400 --out data/pages.jsonl
Read-only, one request per second.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from confluence_ai.client import Confluence  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--cql", required=True)
    ap.add_argument("--most", type=int, default=400)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    c = Confluence(a.base)
    n = 0
    with open(a.out, "w") as f:
        for p in c.pages(a.cql + " order by created desc", expand="body.storage,body.view,version,ancestors,space",
                         most=a.most):
            f.write(json.dumps(dict(id=p["id"], title=p["title"], space=p["space"]["key"],
                                    version=p["version"]["number"], when=p["version"].get("when"),
                                    ancestors=[x.get("title", "") for x in p.get("ancestors", [])],
                                    url=a.base + p["_links"]["webui"], storage=p["body"]["storage"]["value"],
                                    view=p["body"]["view"]["value"])) + "\n")
            n += 1
    print(n, "pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
