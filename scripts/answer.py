"""Experiment 3: answer accuracy with each kind of context, graded by string match (no model grades).

Context arms per question:
  page_md     the source page converted to Markdown (this repo)
  page_text   the source page as plain text (rendered view, tags stripped)
  top5_md     the 5 best BM25 chunks from the Markdown index (the question as query)
  top5_text   the 5 best BM25 chunks from the plain-text index
The model answers with the cell value only. Correct = after folding case, spaces and punctuation at the ends, the
answer equals the gold value, or contains it and is at most three times as long ("lenient" also reported).

Runs the Claude Code CLI (`claude -p`, no tools, a neutral system prompt) with whatever authentication the local CLI
already has; --token-file optionally supplies a CLI token from a file.
    python3 scripts/answer.py --model claude-haiku-5-5 --arms page_md,page_text,top5_md,top5_text --out runs/x.jsonl
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from confluence_ai.bm25 import BM25  # noqa: E402
from confluence_ai.chunk import markdown_chunks, text_chunks  # noqa: E402
from confluence_ai.convert import text_of_html, to_markdown  # noqa: E402

SYSTEM = "You answer questions about wiki pages using only the context the user gives you."
CLI = "claude"
MAX_CHARS = 150_000
LOCK = threading.Lock()
PROMPT = """Answer the question using only the context below (pages from a Confluence wiki).

Context:
{context}

Question: {question}

Reply with the exact value from the table cell only, nothing else. If the context does not contain it, reply NOT FOUND."""


def norm(s: str) -> str:
    """Fold case and spaces; drop Markdown markup (bold, code, <br>, link targets) so a cell copied verbatim from
    Markdown context matches the same cell copied from plain text."""
    s = re.sub(r"[\u200b-\u200d\u2060\ufeff]", "", s)   # zero-width characters (some cells start with one)
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
    s = s.replace("<br>", " ").replace("\\|", "|")
    s = s.lower().replace("**", "").replace("`", "")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s+([,.;:)])", r"\1", s)
    return s.strip(" .,:;\"'")


def grade(ans: str, gold: str) -> tuple[bool, bool]:
    a, g = norm(ans), norm(gold)
    strict = a == g or (g in a and len(a) <= 3 * len(g))
    return strict, g in a


def call(model: str, prompt: str, token: str, timeout: int = 900, effort: str = "low") -> dict:
    env = dict(os.environ, DISABLE_AUTOUPDATER="1")
    if token:
        env = {k: v for k, v in env.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    cmd = [CLI, "-p", "--model", model, "--effort", effort, "--no-session-persistence", "--strict-mcp-config",
           "--setting-sources", "", "--tools", "", "--output-format", "json",
           "--system-prompt", SYSTEM]
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=env, timeout=timeout,
                           cwd="/tmp")
        d = json.loads(r.stdout or "{}")
    except (subprocess.TimeoutExpired, ValueError) as e:
        return dict(error=type(e).__name__)
    models = list((d.get("modelUsage") or {}).keys())
    out = dict(text=d.get("result") or "", answered_model=",".join(models),
               in_tokens=(d.get("usage") or {}).get("input_tokens"))
    if d.get("is_error"):
        out["error"] = (d.get("result") or "error")[:200]
    elif not any(m.split("[")[0] == model for m in models):
        out["error"] = f"model mismatch: {models}"
    return out


def regrade(path: str) -> None:
    """Grade a run file again with the current grade() (the answers are kept)."""
    rows = [json.loads(l) for l in open(path)]
    for r in rows:
        if not r.get("error"):
            r["correct"], r["lenient"] = grade(r["answer"], r["gold"])
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows))


def main() -> int:
    if sys.argv[1:2] == ["regrade"]:
        for p in sys.argv[2:]:
            regrade(p)
        return 0
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default="data/pages.jsonl")
    ap.add_argument("--questions", default="data/questions.jsonl")
    ap.add_argument("--model", required=True)
    ap.add_argument("--arms", default="page_md,page_text,top5_md,top5_text")
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--effort", default="low")
    ap.add_argument("--token-file", default=os.path.join(os.environ.get("CREDENTIALS_DIRECTORY", "/nonexistent"), "oauth"),
                    help="optional file with a CLI token; without it the CLI's own login is used")
    ap.add_argument("--cli", default=os.environ.get("CLAUDE_CLI", CLI))
    a = ap.parse_args()
    pages = {p["id"]: p for p in map(json.loads, open(a.pages))}
    qs = [json.loads(l) for l in open(a.questions)]
    md = {i: to_markdown(p["storage"], p["title"]) for i, p in pages.items()}
    tx = {i: p["title"] + "\n\n" + text_of_html(p["view"]) for i, p in pages.items()}
    arms = a.arms.split(",")
    idx_md = BM25([(i, c) for i, p in pages.items() for c in markdown_chunks(md[i], p["title"])]) if "top5_md" in arms else None
    idx_tx = BM25([(i, c) for i, p in pages.items() for c in text_chunks(tx[i], p["title"])]) if "top5_text" in arms else None
    token = open(a.token_file).read().strip() if os.path.exists(a.token_file) else ""
    globals()["CLI"] = a.cli
    cli_version = subprocess.run([a.cli, "--version"], capture_output=True, text=True).stdout.strip()
    print("CLI", a.cli, cli_version, flush=True)
    done = {(r["qid"], r["arm"]) for r in map(json.loads, open(a.out))} if Path(a.out).exists() else set()

    def context(q, arm):
        if arm == "page_md":
            return md[q["page_id"]][:MAX_CHARS]
        if arm == "page_md_nohash":   # control: heading lines without the leading '#' marks
            return re.sub(r"(?m)^#+ ", "Heading: ", md[q["page_id"]])[:MAX_CHARS]
        if arm == "page_text":
            return tx[q["page_id"]][:MAX_CHARS]
        idx = idx_md if arm == "top5_md" else idx_tx
        hits = idx.chunks(q["question"], 5)
        return "\n\n---\n\n".join(idx.texts[i] for _, i in hits)

    def one(job):
        q, arm = job
        r = call(a.model, PROMPT.format(context=context(q, arm), question=q["question"]), token, effort=a.effort)
        strict, lenient = grade(r.get("text", ""), q["answer"]) if not r.get("error") else (None, None)
        rec = dict(qid=q["qid"], arm=arm, model=a.model, effort=a.effort, cli_version=cli_version, gold=q["answer"], answer=r.get("text", "")[:300],
                   correct=strict, lenient=lenient, **{k: r.get(k) for k in ("error", "answered_model", "in_tokens")})
        with LOCK, open(a.out, "a") as f:
            f.write(json.dumps(rec) + "\n")

    jobs = [(q, arm) for q in qs for arm in arms if (q["qid"], arm) not in done]
    print(len(jobs), "calls", flush=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(one, jobs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
