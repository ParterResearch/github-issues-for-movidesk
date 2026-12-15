"""Convert issue Markdown into the HTML that Movidesk renders.

Movidesk treats the text of ticket actions as HTML: without conversion,
Markdown shows up raw and on a single line. This covers what issues
usually hold (headings, lists, quotes, code, emphasis and links).
Anything else, such as tables, comes out as plain text, line by line.

Every text from GitHub is escaped first, so no HTML in an issue becomes
markup in Movidesk.
"""

import html
import re

COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
FENCE = re.compile(r"^\s*```")
HEADING = re.compile(r"^#{1,6}\s+(\S.*)$")
LIST_ITEM = re.compile(r"^\s*(?:([-*+])|\d+[.)])\s+(.*)$")
TASK = re.compile(r"^\[([ xX])\]\s+")
QUOTE = re.compile(r"^>\s?(.*)$")

CODE_SPAN = re.compile(r"`([^`]+)`")
LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")
URL = re.compile(r"https?://[^\s<]+[^\s<.,;:!?)\]]")
BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
ITALIC = re.compile(r"(?<![*\w])\*(?=\S)(.+?)(?<=\S)\*(?![*\w])")
PLACEHOLDER = re.compile(r"\x00(\d+)\x00")
# ponytail: some inline patterns take quadratic time on crafted lines (64
# KB of "*a " took 14 s). Longer lines keep their text, escaped, without
# emphasis or links; make the patterns linear if real lines get this long.
MAX_INLINE = 2000


def inline(text):
    """Emphasis, code and links inside one line, escaped."""
    if len(text) > MAX_INLINE:
        return html.escape(text)
    saved = []

    def keep(markup):
        saved.append(markup)
        return f"\x00{len(saved) - 1}\x00"

    def anchor(url, label):
        return f'<a href="{url}">{label}</a>'

    text = CODE_SPAN.sub(
        lambda m: keep(f"<code>{html.escape(m.group(1))}</code>"), text
    )
    text = html.escape(text)
    # Links only accept http and https, so no javascript: URL gets in.
    text = LINK.sub(lambda m: keep(anchor(m.group(2), m.group(1))), text)
    text = URL.sub(lambda m: keep(anchor(m.group(0), m.group(0))), text)
    text = BOLD.sub(r"<strong>\1</strong>", text)
    text = ITALIC.sub(r"<em>\1</em>", text)
    return PLACEHOLDER.sub(lambda m: saved[int(m.group(1))], text)


def heading_text(match):
    """The heading without the optional closing #s, which need a space
    before them ("C#" keeps its #). Done in code: a pattern for it backs
    up for ages on long runs of spaces."""
    text = match.group(1).rstrip()
    without = text.rstrip("#")
    if without != text and without[-1:].isspace():
        return without.rstrip()
    return text


def to_html(markdown):
    """The HTML of a Markdown text; an empty text gives an empty string."""
    lines = COMMENT.sub("", markdown or "").replace("\r\n", "\n").split("\n")
    blocks = []
    paragraph = []
    quote = []
    items = []
    list_tag = None

    def flush():
        nonlocal list_tag
        if paragraph:
            blocks.append(f"<p>{'<br>'.join(paragraph)}</p>")
            paragraph.clear()
        if quote:
            blocks.append(f"<blockquote>{'<br>'.join(quote)}</blockquote>")
            quote.clear()
        if items:
            joined = "".join(f"<li>{item}</li>" for item in items)
            blocks.append(f"<{list_tag}>{joined}</{list_tag}>")
            items.clear()
            list_tag = None

    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if FENCE.match(line):
            flush()
            code = []
            while index < len(lines) and not FENCE.match(lines[index]):
                code.append(lines[index])
                index += 1
            index += 1  # the fence that closes the block
            blocks.append(f"<pre>{html.escape(chr(10).join(code))}</pre>")
            continue
        if not line.strip():
            flush()
            continue
        heading = HEADING.match(line)
        if heading:
            flush()
            blocks.append(
                f"<p><strong>{inline(heading_text(heading))}</strong></p>"
            )
            continue
        item = LIST_ITEM.match(line)
        if item:
            tag = "ul" if item.group(1) else "ol"
            if list_tag != tag:
                flush()
                list_tag = tag
            text = item.group(2)
            task = TASK.match(text)
            if task:
                mark = "☐" if task.group(1) == " " else "☑"
                text = f"{mark} {text[task.end():]}"
            items.append(inline(text))
            continue
        quoted = QUOTE.match(line)
        if quoted:
            if paragraph or items:
                flush()
            quote.append(inline(quoted.group(1)))
            continue
        if quote or items:
            flush()
        paragraph.append(inline(line.strip()))
    flush()
    return "".join(blocks)
