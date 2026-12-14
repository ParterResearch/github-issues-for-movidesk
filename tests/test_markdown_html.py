import unittest

from movidesk_mirror.markdown_html import to_html


class ToHtmlTest(unittest.TestCase):
    def test_paragraphs_and_line_breaks(self):
        self.assertEqual(
            to_html("line one\nline two\n\nanother paragraph"),
            "<p>line one<br>line two</p><p>another paragraph</p>",
        )

    def test_heading_becomes_bold(self):
        self.assertEqual(
            to_html("## Context\nText."),
            "<p><strong>Context</strong></p><p>Text.</p>",
        )

    def test_bullet_list(self):
        self.assertEqual(
            to_html("- one\n* two"),
            "<ul><li>one</li><li>two</li></ul>",
        )

    def test_numbered_list(self):
        self.assertEqual(
            to_html("1. one\n2. two"),
            "<ol><li>one</li><li>two</li></ol>",
        )

    def test_task_list(self):
        self.assertEqual(
            to_html("- [ ] todo\n- [x] done"),
            "<ul><li>☐ todo</li><li>☑ done</li></ul>",
        )

    def test_issue_body(self):
        body = (
            "## Context\n\nUsers will upload files.\n\n"
            "## Open points\n\n- Disk size.\n- Backup."
        )

        self.assertEqual(
            to_html(body),
            "<p><strong>Context</strong></p>"
            "<p>Users will upload files.</p>"
            "<p><strong>Open points</strong></p>"
            "<ul><li>Disk size.</li><li>Backup.</li></ul>",
        )

    def test_code_block_keeps_the_text(self):
        self.assertEqual(
            to_html("```bash\nls -la\n  <b>x</b>\n```"),
            "<pre>ls -la\n  &lt;b&gt;x&lt;/b&gt;</pre>",
        )

    def test_quote(self):
        self.assertEqual(
            to_html("> said\n> before"),
            "<blockquote>said<br>before</blockquote>",
        )

    def test_inline(self):
        self.assertEqual(
            to_html("**strong**, *light*, `code` and [link](https://x.y/z)"),
            "<p><strong>strong</strong>, <em>light</em>, <code>code</code> "
            'and <a href="https://x.y/z">link</a></p>',
        )

    def test_bare_url_becomes_a_link(self):
        self.assertEqual(
            to_html("See https://github.com/acme/app/issues/9."),
            '<p>See <a href="https://github.com/acme/app/issues/9">'
            "https://github.com/acme/app/issues/9</a>.</p>",
        )

    def test_html_in_the_issue_becomes_text(self):
        self.assertEqual(
            to_html('<script>alert("x")</script>'),
            "<p>&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;</p>",
        )

    def test_links_only_accept_http(self):
        self.assertEqual(
            to_html("[x](javascript:alert(1))"),
            "<p>[x](javascript:alert(1))</p>",
        )

    def test_template_html_comment_is_removed(self):
        self.assertEqual(
            to_html("before <!-- hint\nfrom the template --> after"),
            "<p>before  after</p>",
        )

    def test_table_becomes_lines_of_text(self):
        self.assertEqual(
            to_html("| a | b |\n| --- | --- |\n| 1 | 2 |"),
            "<p>| a | b |<br>| --- | --- |<br>| 1 | 2 |</p>",
        )

    def test_empty_text(self):
        self.assertEqual(to_html(""), "")
        self.assertEqual(to_html(None), "")


if __name__ == "__main__":
    unittest.main()
