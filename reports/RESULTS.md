# Results (11 December 2026)

Corpus: the 1,436 Kafka Improvement Proposal pages (space KAFKA, title contains "KIP", last edits 2015-01-22 to
2026-12-10) of the Apache Software Foundation's public Confluence (cwiki.apache.org), fetched read-only through the
REST API. Questions: 165, built from page tables by a template (`scripts/questions.py`): the answer is one table cell,
the row key occurs in exactly one page, no model writes or grades anything.

## 1. Conversion fidelity (`fidelity.json`)

Share of the storage source's content found in each output (one needle per code body, per text node of a table
cell or panel, per linked page title, per Jira key), all 1,436 pages:

| Method | Code blocks (3,867) | Table text (27,777) | Panel text (437) | Page links (949) | Jira keys (720) | Characters |
|---|---|---|---|---|---|---|
| Markdown from storage (this repo) | 1.000 | 0.9995 | 0.9954 | 1.000 | 1.000 | 15.1 M |
| Tags stripped from storage | **0.0008** | 0.9923 | 0.9931 | **0.200** | 1.000 | 10.8 M |
| Tags stripped from the rendered view | 1.000 | 0.9995 | 0.9954 | 1.000 | 1.000 | 13.7 M |
| `markdownify` of the rendered view | 1.000 | 0.9821 | 0.9908 | 0.9947 | 1.000 | 15.3 M |

- Stripping tags from the storage format loses almost every code block (they are CDATA inside `ac:` macros) and
  80 % of page links. Any tool that reads `body.storage` must handle the macros; reading `body.view` avoids that.
- The other three keep nearly all text. Text retention does not separate them; layout (tables as tables, fenced
  code) is the difference, and experiment 3 tests whether layout matters for answers.
- Found and fixed while measuring: a block macro inside a list item lost its content (Jira keys 0.936 before the
  fix, `tests/test_convert.py::test_block_macro_inside_list_item`).

## 2. Retrieval (`retrieval.json`)

Is the question's source page in the top 1 / top 5?

| Search | Query | Recall@1 | Recall@5 |
|---|---|---|---|
| Confluence search (CQL `siteSearch`, live) | the question | 0.109 | 0.224 |
| Confluence search | the row key | 0.564 | 0.655 |
| Confluence search | the row key, punctuation replaced by spaces | 0.515 | 0.746 |
| BM25, Markdown chunks (this repo) | the question | **0.897** | **0.988** |
| BM25, Markdown chunks | the row key | 0.764 | 0.915 |
| BM25, plain-text chunks | the question | 0.891 | 0.976 |
| BM25, plain-text chunks | the row key | 0.794 | 0.927 |

- Confluence's own search is the weak link for an AI assistant on this wiki: a natural-language question finds the
  page in the top 5 only 22 % of the time; even the exact row key reaches 65-75 %. 9 keys such as
  `kafka.server:type=raft-metrics,...` make the server return HTTP 500 (query syntax), which the cleaned query avoids.
- A local BM25 index over converted pages finds the page 98-99 % of the time in the top 5. Markdown and plain-text
  chunks are equal here.

## 3. Answering (`answer_summary.txt`)

Claude Haiku 5.5 and Claude Sonnet 5.5 through the Claude Code CLI (`claude -p`, no tools, a neutral system prompt),
asked for the cell value only; correct = the answer equals the cell after folding case, spaces and Markdown markup
(or contains it and is at most three times as long). 165 questions per arm.

Main run: Claude Code CLI 2.1.335, effort low, the same CLI for every arm (strict accuracy, 165 questions):

| Context | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|
| Source page as Markdown (this repo) | 0.721 | **0.970** |
| Source page as plain text | 0.673 | 0.964 |
| Top 5 BM25 Markdown chunks | 0.655 | 0.933 |
| Top 5 BM25 plain-text chunks | 0.661 | 0.903 |

Paired exact McNemar tests (items that flip between two arms):

| Comparison | Haiku | Sonnet |
|---|---|---|
| Markdown vs plain text, whole page | 30 up / 22 down, p 0.33 | 1 / 0, p 1.0 |
| Markdown vs plain text, top 5 chunks | 30 / 31, p 1.0 | 8 / 3, p 0.23 |
| Whole page vs top 5 chunks, Markdown | 31 / 20, p 0.16 | 6 / 0, p **0.031** |
| Whole page vs top 5 chunks, plain text | 29 / 27, p 0.89 | 11 / 1, p **0.006** |

Same questions with CLI 2.1.284 (everything else equal): Haiku 0.921 / 0.909 / 0.879 / 0.818 (page Markdown / page
text / top 5 Markdown / top 5 text), Sonnet 0.970 / 0.964 / 0.939 / 0.921; Markdown vs text again not significant
(Haiku 10 / 8, p 0.81; Sonnet 1 / 0).

- **Markdown vs plain text makes no measurable difference** to answers once retrieval finds the page (no comparison
  is significant, 4 of 4 settings). The converter's value is in what it keeps (code, links: experiment 1), not in
  the table layout.
- **Whole page beats top-5 chunks** for Sonnet (3-6 points, significant in 3 of 4 settings): when a page fits in
  the context, give the model the page, not fragments.
- **Harness settings move Haiku by 20 points.** With the same model id and flags, CLI 2.1.284 gives Haiku 0.909 on
  plain-text pages and CLI 2.1.335 gives 0.673; with effort high, 2.1.335 gives 0.848. The meaning of `--effort low`
  changed between CLI versions. Sonnet is stable (0.964 in both). Pin the CLI version and the effort in any
  comparison, and record them with each result (`answer.py` does since this run).

## Pitfalls found on the way (each one changed a number before it was fixed)

1. **The CLI's default system prompt.** `claude -p` without `--system-prompt` keeps Claude Code's coding-agent
   prompt even with tools off. On a 4-question smoke test Haiku answered 0/4 from Markdown context and once quoted
   its own system prompt; with a one-line neutral system prompt 3/4 (plain text 4/4 both times).
2. **Grading Markdown copies.** A model that reads Markdown copies the cell as Markdown (`` `true`<br>,<br>`false` ``
   for `true, false`). Before the grader folded markup, Markdown context looked 1-5 points worse than plain text;
   after, the difference is gone.
3. **Invisible characters.** Some cells start with a zero-width space; the gold value must be folded the same way.
4. **Mixed CLI versions.** A rerun of two arms picked up another installed CLI (2.1.284) and Haiku's Markdown arms
   jumped from 0.67 to 0.92; the comparison was redone with one pinned CLI per set (above).
5. **Search syntax.** Confluence's search returns HTTP 500 for some literal strings; an agent needs to retry with a
   cleaned query.

## Limits

- One wiki, one page family (design proposals with many tables); questions only cover table lookups.
- Questions use the table's own wording, which favours lexical search (BM25); paraphrased questions would test
  semantic retrieval.
- Not tested yet: an agent that calls Confluence search itself (tool use), embeddings, pages behind login, write-back.
