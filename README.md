# confluence-ai-research

How well can an LLM work with Confluence pages, and what helps? Measured on a real public wiki
(the Apache Software Foundation's Confluence, 1,436 Kafka Improvement Proposal pages), with ground truth that no
model writes or grades.

## Findings (details and every number: [`reports/RESULTS.md`](reports/RESULTS.md))

1. **Retrieval is the weak link, and Confluence's own search is weaker than a local index.** For a question, the
   source page is in Confluence's top 5 search results 22 % of the time (65-75 % when the exact row key is the
   query); a BM25 index over converted pages: 98.8 %.
2. **Read `body.view` or convert the storage format properly.** Stripping tags from `body.storage` loses 99.9 % of
   code blocks (CDATA inside macros) and 80 % of page links. This repo's converter, plain view text and
   `markdownify` keep 98-100 %.
3. **Markdown vs plain text does not change answer accuracy** (no significant difference in 4 of 4 settings,
   Claude Haiku 5.5 and Sonnet 5.5). **Whole pages beat top-5 chunks** for Sonnet (0.964-0.970 vs 0.903-0.939).
4. **Pin the harness.** `claude -p` with its default system prompt answers document questions badly (use
   `--system-prompt`), and the same model and flags gave Haiku 0.673 on one CLI version and 0.909 on another.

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

## Related work (checked 11 December 2026)

- Atlassian's [Rovo MCP server](https://support.atlassian.com/rovo/docs/atlassian-remote-mcp-server/) (cloud-hosted,
  OAuth, acts with the signed-in user's permissions; Jira, Confluence and other Atlassian apps) and its
  [developer docs](https://developer.atlassian.com/cloud/rovo-mcp/).
- [`mcp-atlassian`](https://github.com/sooperset/mcp-atlassian), a community MCP server whose `confluence_search`
  tool takes CQL or plain text (also for Server/Data Center).
- Exporters from storage format to Markdown, e.g. [`confluence-markdown-exporter`](https://pypi.org/project/confluence-markdown-exporter/);
  the format itself: [Confluence Storage Format](https://confluence.atlassian.com/conf711/confluence-storage-format-1044781483.html).
- General RAG chunking and table studies (no Confluence-specific benchmark found):
  [HiChunk, arXiv 2509.11552](https://arxiv.org/abs/2509.11552),
  [PDF parsing and chunking for financial QA, arXiv 2604.12047](https://arxiv.org/abs/2604.12047),
  [LangChain, Benchmarking RAG on tables](https://blog.langchain.com/benchmarking-rag-on-tables/).

## Contributing

[CONTRIBUTING.md](CONTRIBUTING.md) has the setup and the checks. Security: [SECURITY.md](SECURITY.md).

## Licence

Code: MIT. The wiki pages are not redistributed; `scripts/fetch.py` downloads them from the public site.
