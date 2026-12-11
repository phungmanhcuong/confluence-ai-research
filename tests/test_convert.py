from confluence_ai.convert import text_of_html, to_markdown

PAGE = """<h2>Motivation</h2><p>Consumers need <strong>lag</strong> in <em>time</em>.</p>
<ac:structured-macro ac:name="toc"/>
<ac:structured-macro ac:name="code"><ac:parameter ac:name="language">java</ac:parameter>
<ac:plain-text-body><![CDATA[if (a < b && c > d) {
    lag = end - pos;
}]]></ac:plain-text-body></ac:structured-macro>
<table><tbody><tr><th>Name</th><th>Type</th></tr><tr><td><p>records-lag</p></td><td>Long | ms</td></tr></tbody></table>
<ac:structured-macro ac:name="info"><ac:parameter ac:name="title">Note</ac:parameter><ac:rich-text-body>
<p>Defaults to 30 s.</p></ac:rich-text-body></ac:structured-macro>
<ul><li>one<ul><li>nested</li></ul></li><li><ac:link><ri:page ri:content-title="KIP-500"/></ac:link></li></ul>
<p><ac:structured-macro ac:name="jira"><ac:parameter ac:name="key">KAFKA-1234</ac:parameter></ac:structured-macro>
<ac:structured-macro ac:name="status"><ac:parameter ac:name="title">Accepted</ac:parameter></ac:structured-macro></p>
<ac:structured-macro ac:name="expand"><ac:parameter ac:name="title">Rejected</ac:parameter><ac:rich-text-body>
<p>Option B</p></ac:rich-text-body></ac:structured-macro>
<ac:task-list><ac:task><ac:task-status>complete</ac:task-status><ac:task-body>vote</ac:task-body></ac:task></ac:task-list>
"""


def test_markdown_keeps_structure():
    md = to_markdown(PAGE, "KIP-1")
    assert md.startswith("# KIP-1\n")
    assert "## Motivation" in md and "**lag**" in md and "*time*" in md
    assert "```java\nif (a < b && c > d) {\n    lag = end - pos;\n}\n```" in md   # code verbatim, language kept
    assert "| Name | Type |" in md and "| records-lag | Long \\| ms |" in md        # table, pipe escaped
    assert "> **Info: Note**" in md and "> Defaults to 30 s." in md
    assert "- one\n  - nested" in md and "[KIP-500]" in md
    assert "KAFKA-1234" in md and "[Accepted]" in md
    assert "**Rejected**" in md and "Option B" in md
    assert "- [x] vote" in md
    assert "toc" not in md.lower()


def test_baseline_loses_code():
    txt = text_of_html(PAGE)
    assert "records-lag" in txt and "lag = end - pos" not in txt   # a generic extractor drops CDATA bodies


def test_block_macro_inside_list_item():
    page = ('<ul><li><ac:structured-macro ac:name="jira"><ac:parameter ac:name="server">ASF JIRA</ac:parameter>'
            '<ac:parameter ac:name="key">KAFKA-15387</ac:parameter></ac:structured-macro> we removed it</li></ul>')
    md = to_markdown(page)
    assert "KAFKA-15387" in md and "ASF JIRA" not in md
