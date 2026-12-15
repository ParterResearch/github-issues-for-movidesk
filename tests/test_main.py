import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from movidesk_mirror import __main__ as entrypoint
from movidesk_mirror.api import ApiError

TOKENS = {
    "INPUT_GITHUB-TOKEN": "fake-github-token",
    "INPUT_MOVIDESK-TOKEN": "fake-movidesk-token",
    "GITHUB_REPOSITORY": "acme/app",
}
PUSH = {
    **TOKENS,
    "INPUT_MODE": "push",
    "INPUT_PERSON-ID": "111",
    "INPUT_TEAM": "Development",
    "INPUT_SERVICE-ID": "1001",
}
NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


def run(env):
    """(exit code, printed lines) of one run, with fake clients."""
    output = io.StringIO()
    with (
        mock.patch.object(
            entrypoint, "build_clients", return_value=("gh", "md")
        ),
        redirect_stdout(output),
    ):
        code = entrypoint.main(env, now=NOW)
    return code, output.getvalue().splitlines()


class MainTest(unittest.TestCase):
    def test_tokens_are_masked(self):
        code, lines = run(TOKENS)

        self.assertEqual(code, 1)
        self.assertEqual(
            lines[:2],
            [
                "::add-mask::fake-github-token",
                "::add-mask::fake-movidesk-token",
            ],
        )

    def test_config_missing_mode_fails_without_traceback(self):
        code, lines = run(TOKENS)

        self.assertEqual(code, 1)
        self.assertEqual(lines[2], "::error::Missing required input: mode.")

    def test_config_unknown_mode(self):
        code, lines = run({**TOKENS, "INPUT_MODE": "both"})

        self.assertEqual(code, 1)
        self.assertIn("push or pull", lines[-1])

    def test_config_missing_token(self):
        env = {**PUSH, "INPUT_MOVIDESK-TOKEN": ""}

        code, lines = run(env)

        self.assertEqual(code, 1)
        self.assertEqual(lines, ["::add-mask::fake-github-token", mock.ANY])
        self.assertIn("movidesk-token", lines[-1])

    def test_push_handles_the_event(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "event.json"
            path.write_text(json.dumps({"action": "opened"}))
            env = {
                **PUSH,
                "GITHUB_EVENT_NAME": "issues",
                "GITHUB_EVENT_PATH": str(path),
            }
            with mock.patch.object(entrypoint.push, "handle") as handle:
                code, _ = run(env)

        self.assertEqual(code, 0)
        name, event, github, movidesk, config = handle.call_args.args
        self.assertEqual((name, event), ("issues", {"action": "opened"}))
        self.assertEqual((github, movidesk), ("gh", "md"))
        self.assertEqual(config.service_id, 1001)

    def test_pull_runs_with_the_current_time(self):
        env = {**TOKENS, "INPUT_MODE": "pull", "INPUT_LOOKBACK-HOURS": "6"}
        with mock.patch.object(entrypoint.pull, "run") as pull_run:
            code, _ = run(env)

        self.assertEqual(code, 0)
        github, movidesk, config, now = pull_run.call_args.args
        self.assertEqual(config.lookback_hours, 6)
        self.assertEqual(now, NOW)

    def test_api_error_is_reported_without_traceback(self):
        env = {**TOKENS, "INPUT_MODE": "pull"}
        failure = ApiError("GET /tickets: HTTP 401: Unauthorized", 401)
        with mock.patch.object(entrypoint.pull, "run", side_effect=failure):
            code, lines = run(env)

        self.assertEqual(code, 1)
        self.assertEqual(
            lines[-1], "::error::GET /tickets: HTTP 401: Unauthorized"
        )


if __name__ == "__main__":
    unittest.main()
