import io
import socket
import unittest
import urllib.error
from email.message import Message

from movidesk_mirror.api import Api, ApiError

TOKEN = "fake-movidesk-token"


def http_error(code, retry_after=None):
    headers = Message()
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError(
        f"https://api.example/x?token={TOKEN}",
        code,
        "error",
        headers,
        io.BytesIO(b"{}"),
    )


class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def failing(error):
    def opener(request, timeout):
        raise error

    return opener


class ApiTest(unittest.TestCase):
    def api(self, opener, **options):
        return Api(
            "https://api.example",
            params={"token": TOKEN},
            opener=opener,
            sleep=options.pop("sleep", lambda seconds: None),
            **options,
        )

    def test_only_https(self):
        with self.assertRaises(ValueError):
            Api("http://api.example")

    def test_waits_for_retry_after(self):
        answers = [http_error(429, retry_after=7), FakeResponse(b'{"id": 1}')]
        waits = []

        def opener(request, timeout):
            answer = answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        api = self.api(opener, sleep=waits.append)

        self.assertEqual(api.request("POST", "/tickets", body={}), {"id": 1})
        self.assertEqual(waits, [7])

    def test_gives_up_after_three_429(self):
        api = self.api(failing(http_error(429, retry_after=1)))

        with self.assertRaises(ApiError) as caught:
            api.request("GET", "/tickets")
        self.assertEqual(caught.exception.status, 429)

    def test_error_hides_the_token(self):
        api = self.api(failing(http_error(400)))

        with self.assertRaises(ApiError) as caught:
            api.request("PATCH", "/tickets", params={"id": 5}, body={})
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertIn("PATCH /tickets: HTTP 400", str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)
        self.assertTrue(caught.exception.__suppress_context__)

    def test_network_error_hides_the_token(self):
        for error in (
            urllib.error.URLError(socket.gaierror("Name or service unknown")),
            TimeoutError("timed out"),
            ConnectionResetError(),
        ):
            with self.subTest(error=type(error).__name__):
                api = self.api(failing(error))

                with self.assertRaises(ApiError) as caught:
                    api.request("GET", "/tickets")
                self.assertNotIn(TOKEN, str(caught.exception))
                self.assertIn("GET /tickets:", str(caught.exception))
                self.assertTrue(caught.exception.__suppress_context__)

    def test_empty_response_is_none(self):
        api = self.api(lambda request, timeout: FakeResponse(b""))

        self.assertIsNone(api.request("PATCH", "/tickets", body={}))


if __name__ == "__main__":
    unittest.main()
