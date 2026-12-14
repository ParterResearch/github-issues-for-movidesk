"""The GitHub and Movidesk calls the mirror makes."""

from movidesk_mirror.api import Api

GITHUB_API = "https://api.github.com"
MOVIDESK_API = "https://api.movidesk.com/public/v1"
PAGE_SIZE = 100


class GitHub:
    """Issues, comments and milestones of the repository being mirrored."""

    def __init__(self, api, repository):
        self.api = api
        self.prefix = f"/repos/{repository}"

    def _pages(self, path, params=None):
        """Every item of a paginated list."""
        found, page = [], 1
        while True:
            batch = self.api.request(
                "GET",
                f"{self.prefix}{path}",
                params={**(params or {}), "per_page": PAGE_SIZE, "page": page},
            )
            found.extend(batch)
            if len(batch) < PAGE_SIZE:
                return found
            page += 1

    def comments(self, number):
        return self._pages(f"/issues/{number}/comments")

    def comment(self, number, body):
        self.api.request(
            "POST",
            f"{self.prefix}/issues/{number}/comments",
            body={"body": body},
        )

    def milestones(self):
        """Every milestone, open and closed, oldest first."""
        found = self._pages("/milestones", {"state": "all"})
        return sorted(found, key=lambda m: m["number"])

    def set_milestone_description(self, number, description):
        self.api.request(
            "PATCH",
            f"{self.prefix}/milestones/{number}",
            body={"description": description},
        )

    def open_issues(self):
        found = self._pages("/issues", {"state": "open", "direction": "asc"})
        # The issues API also returns pull requests.
        return [issue for issue in found if "pull_request" not in issue]


class Movidesk:
    """The ticket calls: create and update."""

    def __init__(self, api):
        self.api = api

    def create(self, payload):
        return self.api.request("POST", "/tickets", body=payload)["id"]

    def patch(self, ticket_id, payload):
        self.api.request(
            "PATCH", "/tickets", params={"id": ticket_id}, body=payload
        )


def build_clients(github_token, movidesk_token, repository, **api_options):
    """The GitHub and Movidesk clients, authenticated with the tokens."""
    github = GitHub(
        Api(
            GITHUB_API,
            headers={
                "Authorization": f"Bearer {github_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            **api_options,
        ),
        repository,
    )
    movidesk = Movidesk(
        Api(MOVIDESK_API, params={"token": movidesk_token}, **api_options)
    )
    return github, movidesk
