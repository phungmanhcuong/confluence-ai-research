# confluence-ai-research

How well can an LLM work with Confluence pages, and what helps? Measured on a real public wiki
(the Apache Software Foundation's Confluence, 1,436 Kafka Improvement Proposal pages), with ground truth that no
model writes or grades.

Status: work in progress. Results land in `reports/` as each experiment finishes.

## What is here

| Path | What |
|---|---|
| `confluence_ai/client.py` | Read-only Confluence REST client (CQL search, pages with bodies), polite rate limit, retries |
| `confluence_ai/convert.py` | Storage format (XHTML with `ac:`/`ri:` macros) to Markdown: code macros as fenced blocks, GFM tables, panels, expand, links, Jira keys, status, tasks |
| `confluence_ai/chunk.py` | Heading-aware Markdown chunks (code never cut, long tables split with the header repeated); fixed-window text chunks (baseline) |
| `confluence_ai/bm25.py` | BM25 over chunks, pages ranked by their best chunk |
| `scripts/fetch.py` | Download a corpus by CQL (storage + rendered view) |
| `scripts/fidelity.py` | Experiment 1: what survives each conversion |
| `scripts/questions.py` | Questions with known answers, built from page tables by a template |
| `scripts/retrieval.py` | Experiment 2: Confluence's own search vs local BM25 indexes |
| `scripts/answer.py` | Experiment 3: answer accuracy with each kind of context (Claude Code CLI, string-match grading) |

## Experiments

1. **Conversion fidelity.** Needles from the storage source (code bodies, table-cell and panel text, linked page
   titles, Jira keys); share found in each output. Methods: Markdown from storage (this repo), tags stripped from
   storage, tags stripped from the rendered view, `markdownify` of the rendered view.
2. **Retrieval.** Recall@1 and @5 of the source page: Confluence CQL `siteSearch` (live), BM25 over Markdown chunks,
   BM25 over plain-text chunks; the full question or only the row key as the query.
3. **Answering.** Claude Haiku 5.5 and Sonnet 5.5 answer each question from the source page (Markdown or plain
   text) or from the top 5 retrieved chunks; graded by matching the table cell.

## Run

```bash
python3 scripts/fetch.py --base https://cwiki.apache.org/confluence \
    --cql 'space=KAFKA and type=page and title ~ "KIP"' --most 1500 --out data/pages.jsonl
python3 scripts/fidelity.py data/pages.jsonl > reports/fidelity.json
python3 scripts/questions.py data/pages.jsonl > data/questions.jsonl
python3 scripts/retrieval.py data/pages.jsonl data/questions.jsonl > reports/retrieval.json
python3 scripts/answer.py --model claude-haiku-5-5 --out runs/ans-haiku.jsonl
python3 -m pytest -q
```

Standard library only, except `markdownify` (a baseline) and `pytest`. The answering step needs the Claude Code CLI.

## Licence

Code: MIT. The wiki pages are not redistributed; `scripts/fetch.py` downloads them from the public site.
