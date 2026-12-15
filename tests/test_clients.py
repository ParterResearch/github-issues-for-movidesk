import json
import unittest
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

from movidesk_mirror.clients import build_clients


class RecordingOpener:
    """Answers every request with an empty JSON list and records it."""

    def __init__(self):
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        return Response()


class Response:
    def __init__(self, body=b"[]"):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return self.body


class ScriptedOpener(RecordingOpener):
    """Answers each request with the next JSON body of `answers`."""

    def __init__(self, *answers):
        super().__init__()
        self.answers = list(answers)

    def __call__(self, request, timeout):
        self.requests.append(request)
        return Response(json.dumps(self.answers.pop(0)).encode())


class PullCallsTest(unittest.TestCase):
    def test_updated_since_reads_every_page(self):
        first = [{"id": n} for n in range(100)]
        opener = ScriptedOpener(first, [{"id": 100}])
        _, movidesk = build_clients("gh", "md", "acme/app", opener=opener)

        tickets = movidesk.updated_since(
            datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
        )

        self.assertEqual(len(tickets), 101)
        first_query, second_query = (
            parse_qs(urlsplit(r.full_url).query) for r in opener.requests
        )
        self.assertEqual(
            first_query["$filter"], ["lastUpdate ge 2026-12-10T12:00:00Z"]
        )
        self.assertIn("description,isDeleted;", first_query["$expand"][0])
        self.assertEqual(first_query["$skip"], ["0"])
        self.assertEqual(second_query["$skip"], ["100"])

    def test_last_reopened_is_the_latest_reopen(self):
        opener = ScriptedOpener(
            [
                {"event": "reopened", "created_at": "2026-12-01T10:00:00Z"},
                {"event": "closed", "created_at": "2026-12-02T10:00:00Z"},
                {"event": "reopened", "created_at": "2026-12-03T10:00:00Z"},
            ]
        )
        github, _ = build_clients("gh", "md", "acme/app", opener=opener)

        self.assertEqual(github.last_reopened(9), "2026-12-03T10:00:00Z")

    def test_never_reopened(self):
        github, _ = build_clients(
            "gh", "md", "acme/app", opener=ScriptedOpener([])
        )

        self.assertIsNone(github.last_reopened(9))

    def test_closing_sends_the_reason(self):
        opener = ScriptedOpener(None, None)
        github, _ = build_clients("gh", "md", "acme/app", opener=opener)

        github.set_issue_state(9, "closed", "not_planned")
        github.set_issue_state(9, "open")

        closing, reopening = (json.loads(r.data) for r in opener.requests)
        self.assertEqual(
            closing, {"state": "closed", "state_reason": "not_planned"}
        )
        self.assertEqual(reopening, {"state": "open"})


class BuildClientsTest(unittest.TestCase):
    def test_tokens_go_where_each_api_expects(self):
        opener = RecordingOpener()
        github, movidesk = build_clients(
            "fake-github-token",
            "fake-movidesk-token",
            "acme/app",
            opener=opener,
        )

        github.comments(9)
        movidesk.patch(5, {})

        to_github, to_movidesk = opener.requests
        self.assertEqual(
            to_github.full_url,
            "https://api.github.com/repos/acme/app/issues/9/comments"
            "?per_page=100&page=1",
        )
        self.assertEqual(
            to_github.get_header("Authorization"), "Bearer fake-github-token"
        )
        self.assertTrue(
            to_movidesk.full_url.startswith(
                "https://api.movidesk.com/public/v1/tickets?"
            )
        )
        self.assertIn("token=fake-movidesk-token", to_movidesk.full_url)
        self.assertIsNone(to_movidesk.get_header("Authorization"))


if __name__ == "__main__":
    unittest.main()
