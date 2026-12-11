"""Confluence storage format (XHTML with ac:/ri: elements) to Markdown, for LLM use. Stdlib only.

Kept: headings, paragraphs, lists, GFM tables (cell text on one line), code and noformat macros as fenced blocks
(language kept), info/note/warning/tip/panel bodies as quoted blocks with their kind, expand bodies (with the title),
page links as their title, Jira macros as the issue key, status lozenges, images as their file name, task lists.
Dropped: layout wrappers (their content is kept), table-of-contents, children, attachments lists.

Also here: the two baselines the report compares with: `text_of_html` (a generic HTML text extractor: what a
connector gets when it strips tags from storage or view HTML).
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser

VOID = {"br", "hr", "img", "col", "ri:page", "ri:attachment", "ri:url", "ri:user", "ri:space", "ac:emoticon",
        "ac:parameter-void", "meta", "input"}
DROP_MACROS = {"toc", "children", "attachments", "recently-updated", "contentbylabel", "pagetree", "livesearch",
               "toc-zone", "create-from-template", "space-details", "anchor"}
PANELS = {"info", "note", "warning", "tip", "panel", "success", "error"}


class Node:
    __slots__ = ("tag", "attrs", "kids", "parent")

    def __init__(self, tag: str, attrs: dict, parent: "Node | None"):
        self.tag, self.attrs, self.kids, self.parent = tag, attrs, [], parent

    def find(self, tag: str) -> "Node | None":
        for k in self.kids:
            if isinstance(k, Node):
                if k.tag == tag:
                    return k
                f = k.find(tag)
                if f is not None:
                    return f
        return None

    def children(self, tag: str) -> list["Node"]:
        return [k for k in self.kids if isinstance(k, Node) and k.tag == tag]

    def text(self) -> str:
        return "".join(k if isinstance(k, str) else k.text() for k in self.kids)


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, dict(attrs), self.cur)
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.kids.append(Node(tag, dict(attrs), self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag:
            n = n.parent
        if n is not None and n.parent is not None:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.kids.append(data)

    def unknown_decl(self, data):   # <![CDATA[ ... ]]> (code macro bodies)
        if data.startswith("CDATA["):
            self.cur.kids.append(Raw(data[6:]))


class Raw(str):
    """CDATA text: kept verbatim (no whitespace folding)."""


def parse(storage: str) -> Node:
    p = _Tree()
    p.feed(storage)
    p.close()
    return p.root


def _param(macro: Node, name: str) -> str | None:
    for k in macro.kids:
        if isinstance(k, Node) and k.tag == "ac:parameter" and k.attrs.get("ac:name") == name:
            return k.text().strip()
    return None


def _inline(n, out: list[str]) -> None:
    """Inline content of a node into out (no block breaks)."""
    if isinstance(n, str):
        out.append(n if isinstance(n, Raw) else re.sub(r"\s+", " ", n))
        return
    t = n.tag
    if t == "br":
        out.append("\n")
        return
    if t in ("strong", "b"):
        s = _inline_str(n)
        out.append(f"**{s.strip()}**" if s.strip() else s)
        return
    if t in ("em", "i"):
        s = _inline_str(n)
        out.append(f"*{s.strip()}*" if s.strip() else s)
        return
    if t == "code":
        out.append("`" + n.text().replace("`", "'") + "`")
        return
    if t == "a":
        s, href = _inline_str(n).strip(), n.attrs.get("href", "")
        out.append(f"[{s}]({href})" if href and s else s)
        return
    if t == "ac:link":
        page = n.find("ri:page")
        body = n.find("ac:link-body") or n.find("ac:plain-text-link-body")
        title = (body.text().strip() if body is not None else "") or (page.attrs.get("ri:content-title", "") if page is not None else "")
        if not title:
            att = n.find("ri:attachment")
            title = att.attrs.get("ri:filename", "") if att is not None else ""
        out.append(f"[{title}]" if title else "")
        return
    if t == "ac:image":
        att, url = n.find("ri:attachment"), n.find("ri:url")
        name = att.attrs.get("ri:filename") if att is not None else (url.attrs.get("ri:value") if url is not None else "")
        out.append(f"![{name or 'image'}]")
        return
    if t == "ac:emoticon":
        return
    if t == "time":
        out.append(n.attrs.get("datetime", n.text()))
        return
    if t == "ac:structured-macro":
        name = n.attrs.get("ac:name", "")
        if name == "status":
            out.append(f"[{_param(n, 'title') or ''}]")
            return
        if name == "jira":
            out.append(_param(n, "key") or _param(n, "jqlQuery") or "")
            return
        if name in DROP_MACROS:
            return
        out.append(_blocks_str(n))   # rare: block macro inside inline context
        return
    if t in ("ac:parameter",):
        return
    for k in n.kids:
        _inline(k, out)


def _inline_str(n) -> str:
    out: list[str] = []
    for k in (n.kids if isinstance(n, Node) else [n]):
        _inline(k, out)
    return "".join(out)


BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "pre", "blockquote", "hr", "div",
         "ac:structured-macro", "ac:layout", "ac:layout-section", "ac:layout-cell", "ac:rich-text-body",
         "ac:task-list", "section", "tbody", "thead", "dl"}


def _cell(n: Node) -> str:
    s = _blocks_str(n).strip()
    s = re.sub(r"\n{2,}", "\n", s).replace("\n", "<br>").replace("|", "\\|")
    return s


def _table(n: Node) -> str:
    rows = []
    def walk(x: Node):
        for k in x.kids:
            if isinstance(k, Node):
                if k.tag == "tr":
                    rows.append([_cell(c) for c in k.kids if isinstance(c, Node) and c.tag in ("td", "th")])
                elif k.tag != "table":   # nested tables stay inside their cell
                    walk(k)
    walk(n)
    rows = [r for r in rows if r]
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def _list(n: Node, depth: int) -> str:
    lines, i = [], 0
    for k in n.kids:
        if not (isinstance(k, Node) and k.tag == "li"):
            continue
        i += 1
        mark = f"{i}." if n.tag == "ol" else "-"
        inline, nested = [], []
        for c in k.kids:
            if isinstance(c, Node) and c.tag in ("ul", "ol"):
                nested.append(_list(c, depth + 1))
            elif isinstance(c, Node) and c.tag in BLOCK:
                part: list[str] = []
                _block(c, part)   # the node itself (a macro is rendered as a macro, not just its children)
                inline.append(" ".join(x.strip().replace("\n", " ") for x in part))
            else:
                inline.append(_inline_str(_wrap(c)))
        lines.append("  " * depth + f"{mark} " + re.sub(r"[ \t]+", " ", "".join(inline)).strip())
        lines += [x for x in nested if x]
    return "\n".join(lines)


def _wrap(c) -> Node:
    w = Node("span", {}, None)
    w.kids = [c]
    return w


def _macro(n: Node) -> str:
    name = n.attrs.get("ac:name", "")
    if name in DROP_MACROS:
        return ""
    if name in ("code", "noformat"):
        body = n.find("ac:plain-text-body")
        code = body.text() if body is not None else ""
        lang = (_param(n, "language") or "") if name == "code" else ""
        title = _param(n, "title")
        fence = "```" if "```" not in code else "~~~~"
        return (f"**{title}**\n" if title else "") + f"{fence}{lang}\n{code.strip(chr(10))}\n{fence}"
    body = n.find("ac:rich-text-body")
    inner = _blocks_str(body).strip() if body is not None else ""
    if name in PANELS:
        title = _param(n, "title")
        head = f"**{name.capitalize()}{': ' + title if title else ''}**"
        return "\n".join("> " + l if l else ">" for l in (head + "\n" + inner).split("\n"))
    if name == "expand":
        return f"**{_param(n, 'title') or 'Details'}**\n\n{inner}"
    if name == "jira":
        return _param(n, "key") or _param(n, "jqlQuery") or ""
    if name == "status":
        return f"[{_param(n, 'title') or ''}]"
    if body is not None:   # excerpt, details, section, column, any other macro with a rich body
        return inner
    plain = n.find("ac:plain-text-body")
    return plain.text().strip() if plain is not None else ""


def _block(n, out: list[str]) -> None:
    if isinstance(n, str):
        s = n if isinstance(n, Raw) else re.sub(r"\s+", " ", n)
        if s.strip():
            out.append(s.strip())
        return
    t = n.tag
    if t in ("h1", "h2", "h3", "h4", "h5", "h6"):
        s = _inline_str(n).strip()
        if s:
            out.append("#" * int(t[1]) + " " + s)
    elif t == "p":
        s = _inline_str(n).strip()
        if s:
            out.append(s)
    elif t in ("ul", "ol"):
        s = _list(n, 0)
        if s:
            out.append(s)
    elif t == "table":
        s = _table(n)
        if s:
            out.append(s)
    elif t == "pre":
        out.append("```\n" + n.text().strip("\n") + "\n```")
    elif t == "blockquote":
        s = _blocks_str(n).strip()
        if s:
            out.append("\n".join("> " + l for l in s.split("\n")))
    elif t == "hr":
        out.append("---")
    elif t == "ac:structured-macro" or t == "ac:macro":
        s = _macro(n)
        if s.strip():
            out.append(s)
    elif t == "ac:task-list":
        for task in n.children("ac:task"):
            st, body = task.find("ac:task-status"), task.find("ac:task-body")
            done = st is not None and st.text().strip() == "complete"
            out.append(f"- [{'x' if done else ' '}] " + (_inline_str(body).strip() if body is not None else ""))
    elif t in BLOCK or t in ("root", "span", "ac:layout", "ac:placeholder") or any(
            isinstance(k, Node) and k.tag in BLOCK for k in n.kids):
        if t == "ac:placeholder":
            return
        for k in n.kids:
            _block(k, out)
    else:
        s = _inline_str(_wrap(n)).strip()
        if s:
            out.append(s)


def _blocks_str(n: Node | None) -> str:
    if n is None:
        return ""
    out: list[str] = []
    for k in n.kids:
        _block(k, out)
    return "\n\n".join(out)


def to_markdown(storage: str, title: str | None = None) -> str:
    md = _blocks_str(parse(storage))
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    return (f"# {title}\n\n" if title else "") + md


def text_of_html(markup: str) -> str:
    """Baseline: a generic HTML text extractor (text nodes only, like stripping tags). CDATA is dropped, as a
    generic HTML parser does; whitespace folded per text node."""
    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.parts: list[str] = []

        def handle_data(self, d):
            if d.strip():
                self.parts.append(re.sub(r"\s+", " ", d.strip()))
    p = P()
    p.feed(markup)
    return "\n".join(p.parts) + "\n"


def unescape(s: str) -> str:
    return html.unescape(s)
