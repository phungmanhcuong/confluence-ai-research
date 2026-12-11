"""Read-only Confluence REST client (Server/Data Center API v1; Cloud serves the same paths under /wiki/rest/api).

Stdlib only. Polite by default: one request per `min_interval` seconds, retries on 429/5xx with Retry-After.
Authentication is optional (public sites need none): a personal access token (Server/DC) or email + API token (Cloud).
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request


class Confluence:
    def __init__(self, base: str, token: str | None = None, email: str | None = None, min_interval: float = 1.0,
                 user_agent: str = "confluence-ai-research/0.1"):
        self.base = base.rstrip("/")
        self.headers = {"Accept": "application/json", "User-Agent": user_agent}
        if token and email:
            self.headers["Authorization"] = "Basic " + base64.b64encode(f"{email}:{token}".encode()).decode()
        elif token:
            self.headers["Authorization"] = f"Bearer {token}"
        self.min_interval = min_interval
        self._last = 0.0

    def get(self, path: str, **params) -> dict:
        url = f"{self.base}/rest/api/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for attempt in range(6):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=self.headers), timeout=60) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and attempt < 5:
                    time.sleep(float(e.headers.get("Retry-After") or 2 ** attempt * 5))
                    continue
                raise
            except urllib.error.URLError:
                if attempt < 5:
                    time.sleep(2 ** attempt * 5)
                    continue
                raise
        raise RuntimeError("unreachable")

    def search(self, cql: str, limit: int = 25, start: int = 0, expand: str | None = None) -> dict:
        """CQL search over content (e.g. 'space=KAFKA and type=page and text ~ "consumer lag"')."""
        params = dict(cql=cql, limit=limit, start=start)
        if expand:
            params["expand"] = expand
        return self.get("content/search", **params)

    def page(self, page_id: str, expand: str = "body.storage,version,ancestors,space") -> dict:
        return self.get(f"content/{page_id}", expand=expand)

    def pages(self, cql: str, expand: str = "body.storage,version,ancestors,space", batch: int = 25, most: int = 10 ** 9):
        """Every page a CQL query matches, with its body, in batches."""
        start = 0
        while start < most:
            d = self.search(cql, limit=min(batch, most - start), start=start, expand=expand)
            rows = d.get("results", [])
            yield from rows
            if len(rows) < batch or not d.get("_links", {}).get("next"):
                return
            start += len(rows)
