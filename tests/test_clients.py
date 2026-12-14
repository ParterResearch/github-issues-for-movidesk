import unittest

from movidesk_mirror.clients import build_clients


class RecordingOpener:
    """Answers every request with an empty JSON list and records it."""

    def __init__(self):
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        return Response()


class Response:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def read(self):
        return b"[]"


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
