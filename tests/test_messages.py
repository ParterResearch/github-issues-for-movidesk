import string
import unittest

from movidesk_mirror.messages import MESSAGES, text


def fields(template):
    return {name for _, name, _, _ in string.Formatter().parse(template)}


class MessagesTest(unittest.TestCase):
    def test_messages_every_language_has_the_same_texts(self):
        english = MESSAGES["en"]
        for language, messages in MESSAGES.items():
            with self.subTest(language=language):
                self.assertEqual(messages.keys(), english.keys())
                for key, template in messages.items():
                    self.assertEqual(fields(template), fields(english[key]))

    def test_messages_values_are_not_templates(self):
        self.assertEqual(
            text("en", "issue_reopened", url="{url} {0}"),
            "Issue reopened on GitHub: {url} {0}",
        )


if __name__ == "__main__":
    unittest.main()
