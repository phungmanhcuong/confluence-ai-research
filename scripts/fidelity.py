"""Experiment 1: how much of a page's content survives each conversion (deterministic, no model).

Needles come from the storage source: code/noformat macro bodies, table cell texts, panel (info/note/warning/tip/
panel) texts, linked page titles, Jira keys. Table cells and panels give one needle per text node (4+ characters), so a method is not
penalised for putting line breaks between paragraphs. A needle counts as kept if its text (whitespace folded, markup
characters removed on both sides) occurs in the converted output.

    python3 scripts/fidelity.py data/pages.jsonl > reports/fidelity.json
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from confluence_ai.convert import Node, parse, text_of_html, to_markdown  # noqa: E402

try:
    from markdownify import markdownify
except ImportError:
    markdownify = None


def plain(s: str) -> str:
    s = s.replace("\\|", "|").replace("<br>", " ")
    s = re.sub(r"[*`#>\[\]_~]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def walk(n):
    yield n
    for k in n.kids:
        if isinstance(k, Node):
            yield from walk(k)


def pieces(n: Node) -> list[str]:
    """The text nodes under n with at least 4 characters after folding (each one a needle)."""
    out = []
    for x in walk(n):
        out += [k for k in x.kids if isinstance(k, str) and len(plain(k)) >= 4]
    return out


def needles(storage: str) -> dict[str, list[str]]:
    root = parse(storage)
    out = dict(code=[], table_cell=[], panel=[], page_link=[], jira=[])
    for n in walk(root):
        if n.tag == "ac:structured-macro":
            name = n.attrs.get("ac:name", "")
            if name in ("code", "noformat"):
                b = n.find("ac:plain-text-body")
                if b is not None and b.text().strip():
                    out["code"].append(b.text())
            elif name in ("info", "note", "warning", "tip", "panel"):
                b = n.find("ac:rich-text-body")
                if b is not None:
                    out["panel"] += pieces(b)
            elif name == "jira":
                for k in n.kids:
                    if isinstance(k, Node) and k.attrs.get("ac:name") == "key":
                        out["jira"].append(k.text())
        elif n.tag in ("td", "th"):
            if not any(isinstance(x, Node) and x.tag == "table" for x in walk(n) if x is not n):
                out["table_cell"] += pieces(n)
        elif n.tag == "ri:page" and n.parent is not None and n.parent.tag == "ac:link":
            body = n.parent.find("ac:link-body") or n.parent.find("ac:plain-text-link-body")
            t = (body.text() if body is not None else "") or n.attrs.get("ri:content-title", "")
            if t.strip():
                out["page_link"].append(t)
    return {k: [plain(x) for x in v if plain(x)] for k, v in out.items()}


def main() -> int:
    pages = [json.loads(l) for l in open(sys.argv[1])]
    methods = {
        "A_markdown_from_storage": lambda p: to_markdown(p["storage"], p["title"]),
        "B_strip_tags_storage": lambda p: text_of_html(p["storage"]),
        "C_strip_tags_view": lambda p: text_of_html(p["view"]),
    }
    if markdownify:
        methods["D_markdownify_view"] = lambda p: markdownify(p["view"], heading_style="ATX")
    kept = {m: {k: [0, 0] for k in ("code", "table_cell", "panel", "page_link", "jira")} for m in methods}
    chars = {m: 0 for m in methods}
    per_page = []
    for p in pages:
        nd = needles(p["storage"])
        row = dict(id=p["id"])
        for m, f in methods.items():
            out = f(p)
            chars[m] += len(out)
            hay = plain(out)
            for k, v in nd.items():
                hit = sum(x in hay for x in v)
                kept[m][k][0] += hit
                kept[m][k][1] += len(v)
            row[m] = {k: [sum(x in hay for x in v), len(v)] for k, v in nd.items()}
        per_page.append(row)
    res = dict(pages=len(pages), methods={
        m: dict(chars=chars[m], **{k: dict(kept=a, total=b, share=round(a / b, 4) if b else None)
                                    for k, (a, b) in kept[m].items()}) for m in methods})
    print(json.dumps(res, indent=1))
    Path("reports/fidelity_pages.jsonl").write_text("\n".join(json.dumps(r) for r in per_page) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
