import unittest

from movidesk_mirror.config import (
    ConfigError,
    pull_config,
    push_config,
    tokens,
)

REQUIRED = {
    "INPUT_PERSON-ID": "111",
    "INPUT_TEAM": "Development",
    "INPUT_SERVICE-ID": "1001",
    "GITHUB_REPOSITORY": "acme/app",
}


class PushConfigTest(unittest.TestCase):
    def test_defaults(self):
        config = push_config(REQUIRED)

        self.assertEqual(config.service_id, 1001)
        self.assertEqual(config.bug_label, "bug")
        self.assertEqual(config.bug_service_id, 1001)
        self.assertEqual(config.category, "")
        self.assertEqual(config.status_new, "Novo")
        self.assertEqual(config.status_resolved, "Resolvido")
        self.assertEqual(config.status_closed, "Fechado")
        self.assertEqual(config.subject_prefix, "app")
        self.assertEqual(config.language, "en")

    def test_bug_values_fall_back_to_the_regular_ones(self):
        config = push_config(
            {**REQUIRED, "INPUT_CATEGORY": "Dev", "INPUT_URGENCY": "Low"}
        )

        self.assertEqual(config.bug_category, "Dev")
        self.assertEqual(config.bug_urgency, "Low")

    def test_every_input(self):
        config = push_config(
            {
                **REQUIRED,
                "INPUT_BUG-SERVICE-ID": " 2002 ",
                "INPUT_BUG-CATEGORY": "Incident",
                "INPUT_BUG-URGENCY": "Urgent",
                "INPUT_BUG-LABEL": "defect",
                "INPUT_STATUS-NEW": "Backlog",
                "INPUT_SUBJECT-PREFIX": "acme",
                "INPUT_LANGUAGE": "pt-BR",
            }
        )

        self.assertEqual(config.bug_service_id, 2002)
        self.assertEqual(config.bug_category, "Incident")
        self.assertEqual(config.bug_urgency, "Urgent")
        self.assertEqual(config.bug_label, "defect")
        self.assertEqual(config.status_new, "Backlog")
        self.assertEqual(config.subject_prefix, "acme")
        self.assertEqual(config.language, "pt-BR")

    def test_config_missing_inputs(self):
        with self.assertRaisesRegex(ConfigError, "person-id, team"):
            push_config({"INPUT_SERVICE-ID": "1", "INPUT_TEAM": " "})

    def test_config_service_must_be_a_number(self):
        with self.assertRaisesRegex(ConfigError, "service-id"):
            push_config({**REQUIRED, "INPUT_SERVICE-ID": "abc"})

    def test_config_unknown_language(self):
        with self.assertRaisesRegex(ConfigError, "en, pt-BR"):
            push_config({**REQUIRED, "INPUT_LANGUAGE": "fr"})


class PullConfigTest(unittest.TestCase):
    def test_defaults(self):
        config = pull_config({})

        self.assertEqual(config.lookback_hours, 48)
        self.assertFalse(config.include_internal_actions)
        self.assertEqual(config.language, "en")

    def test_every_input(self):
        config = pull_config(
            {
                "INPUT_LOOKBACK-HOURS": "72",
                "INPUT_INCLUDE-INTERNAL-ACTIONS": " True ",
                "INPUT_LANGUAGE": "pt-BR",
            }
        )

        self.assertEqual(config.lookback_hours, 72)
        self.assertTrue(config.include_internal_actions)
        self.assertEqual(config.language, "pt-BR")

    def test_config_flag_must_be_true_or_false(self):
        with self.assertRaisesRegex(ConfigError, "include-internal-actions"):
            pull_config({"INPUT_INCLUDE-INTERNAL-ACTIONS": "yes"})

    def test_config_lookback_must_be_positive(self):
        for value in ("0", "-5", "two"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ConfigError, "lookback-hours"):
                    pull_config({"INPUT_LOOKBACK-HOURS": value})


class TokensTest(unittest.TestCase):
    def test_both_tokens_are_required(self):
        with self.assertRaisesRegex(ConfigError, "movidesk-token"):
            tokens({"INPUT_GITHUB-TOKEN": "gh"})

    def test_tokens(self):
        env = {"INPUT_GITHUB-TOKEN": "gh", "INPUT_MOVIDESK-TOKEN": "md"}

        self.assertEqual(tokens(env), ("gh", "md"))

    def test_config_does_not_hold_the_tokens(self):
        env = {**REQUIRED, "INPUT_MOVIDESK-TOKEN": "fake-movidesk-token"}

        self.assertNotIn("fake-movidesk-token", repr(push_config(env)))


if __name__ == "__main__":
    unittest.main()
