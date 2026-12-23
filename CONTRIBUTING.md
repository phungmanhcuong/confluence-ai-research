# Contributing

The most useful things to send are a page that converts badly, or a question the retrieval gets wrong.

## Set up

```bash
git clone https://github.com/phungmanhcuong/confluence-ai-research && cd confluence-ai-research
python3 -m pip install markdownify pytest
```

## Check your change

```bash
python3 -m pytest -q     # no network, no model
```

## Rules

- **A test first.** A fix to the converter comes with a small page that fails without it.
- **Do not commit wiki pages.** `scripts/fetch.py` downloads them; they are not ours to publish.
- **A number needs its run.** Change [reports/RESULTS.md](reports/RESULTS.md) only together with the script output it
  comes from, and name the model.
- `scripts/answer.py` calls a model through the Claude Code CLI and costs money. It is not needed for a pull request.
