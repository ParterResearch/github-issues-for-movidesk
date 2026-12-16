import unittest
from dataclasses import replace

from movidesk_mirror import push
from movidesk_mirror.config import PushConfig

CONFIG = PushConfig(
    person_id="111",
    team="Development",
    service_id=1001,
    category="Development",
    urgency="Medium",
    bug_label="bug",
    bug_service_id=2002,
    bug_category="Incident",
    bug_urgency="Urgent",
    status_new="Backlog",
    status_resolved="Resolved",
    status_closed="Closed",
    subject_prefix="app",
    language="en",
)


def make_issue(number=9, labels=(), **extra):
    issue = {
        "number": number,
        "title": "File storage",
        "body": "Issue description.",
        "html_url": f"https://github.com/acme/app/issues/{number}",
        "user": {"login": "octocat"},
        "labels": [{"name": name} for name in labels],
        "state": "open",
        "state_reason": None,
    }
    issue.update(extra)
    return issue


def make_milestone(number=3, ticket_id=None, **extra):
    description = "Dashboard screens."
    if ticket_id is not None:
        description += f"\n\n<!-- movidesk:{ticket_id} -->"
    milestone = {
        "number": number,
        "title": "M2 · Dashboard",
        "description": description,
        "html_url": f"https://github.com/acme/app/milestone/{number}",
        "state": "open",
    }
    milestone.update(extra)
    return milestone


class FakeGitHub:
    """Keeps comments and milestones in memory."""

    def __init__(self, comments=None, issues=(), milestones=()):
        self.comments_by_issue = comments or {}
        self.issues = list(issues)
        self.milestone_list = list(milestones)
        self.descriptions = {}

    def milestones(self):
        return self.milestone_list

    def milestone(self, number):
        """The milestone as it is now, with what the mirror wrote."""
        found = next(
            (m for m in self.milestone_list if m["number"] == number),
            make_milestone(number),
        )
        if number in self.descriptions:
            found = {**found, "description": self.descriptions[number]}
        return found

    def set_milestone_description(self, number, description):
        self.descriptions[number] = description

    def comments(self, number):
        return self.comments_by_issue.get(number, [])

    def comment(self, number, body):
        self.comments_by_issue.setdefault(number, []).append(
            {"body": body, "user": {"login": push.BOT_LOGIN}}
        )

    def open_issues(self):
        return self.issues


class FakeMovidesk:
    """Records what would be sent to Movidesk."""

    def __init__(self):
        self.created = []
        self.patches = []

    def create(self, payload):
        self.created.append(payload)
        return 500 + len(self.created)

    def patch(self, ticket_id, payload):
        self.patches.append((ticket_id, payload))


def linked_comment(ticket_id):
    return {
        "body": push.link_comment(ticket_id, CONFIG),
        "user": {"login": push.BOT_LOGIN},
    }


class TicketPayloadTest(unittest.TestCase):
    def test_regular_issue(self):
        payload = push.ticket_payload(make_issue(), CONFIG)

        self.assertEqual(payload["subject"], "app #9: File storage")
        self.assertEqual(payload["serviceFirstLevelId"], 1001)
        self.assertEqual(payload["category"], "Development")
        self.assertEqual(payload["urgency"], "Medium")
        self.assertEqual(payload["status"], "Backlog")
        self.assertEqual(payload["sequence"], 9)
        self.assertEqual(payload["ownerTeam"], "Development")
        self.assertEqual(payload["clients"], [{"id": "111"}])
        self.assertEqual(payload["actions"][0]["type"], push.INTERNAL)

    def test_bug_label_opens_an_incident(self):
        payload = push.ticket_payload(make_issue(labels=["bug"]), CONFIG)

        self.assertEqual(payload["serviceFirstLevelId"], 2002)
        self.assertEqual(payload["category"], "Incident")
        self.assertEqual(payload["urgency"], "Urgent")

    def test_bug_label_is_configurable(self):
        config = replace(CONFIG, bug_label="defect")

        bug = push.ticket_payload(make_issue(labels=["defect"]), config)
        other = push.ticket_payload(make_issue(labels=["bug"]), config)

        self.assertEqual(bug["serviceFirstLevelId"], 2002)
        self.assertEqual(other["serviceFirstLevelId"], 1001)

    def test_empty_category_is_not_sent(self):
        config = replace(
            CONFIG, category="", urgency="", bug_category="", bug_urgency=""
        )

        for labels in ((), ("bug",)):
            with self.subTest(labels=labels):
                payload = push.ticket_payload(
                    make_issue(labels=labels), config
                )
                self.assertNotIn("category", payload)
                self.assertNotIn("urgency", payload)

    def test_labels_become_tags(self):
        issue = make_issue(labels=["maintenance", "business-request"])

        payload = push.ticket_payload(issue, CONFIG)

        self.assertEqual(payload["tags"], ["business-request", "maintenance"])

    def test_opening_action_is_html(self):
        issue = make_issue(body="## Context\n\n- one\n- two")

        description = push.ticket_payload(issue, CONFIG)["actions"][0][
            "description"
        ]

        self.assertIn(
            '<a href="https://github.com/acme/app/issues/9">', description
        )
        self.assertIn(
            "<p><strong>Context</strong></p><ul><li>one</li><li>two</li></ul>",
            description,
        )

    def test_issue_without_body(self):
        payload = push.ticket_payload(make_issue(body=None), CONFIG)

        self.assertIn("(no description)", payload["actions"][0]["description"])


class LanguageTest(unittest.TestCase):
    """pt-BR writes the same texts the scripts this action came from."""

    PT = replace(CONFIG, language="pt-BR")

    def test_messages_pt_br_link_comment(self):
        self.assertEqual(
            push.link_comment(77, self.PT),
            "Ticket no Movidesk: #77\n\n<!-- movidesk:77 -->",
        )

    def test_messages_pt_br_opening(self):
        description = push.ticket_payload(make_issue(body=None), self.PT)[
            "actions"
        ][0]["description"]

        self.assertIn("Issue #9 aberta no GitHub por octocat:", description)
        self.assertIn("(sem descrição)", description)

    def test_messages_pt_br_closing(self):
        issue = make_issue(state="closed", state_reason="not_planned")

        note = push.closing_update(issue, self.PT)["actions"][0]

        self.assertIn("Issue fechada como não planejada:", note["description"])

    def test_messages_en_closing(self):
        issue = make_issue(state="closed", state_reason="duplicate")

        note = push.closing_update(issue, CONFIG)["actions"][0]

        self.assertIn("Issue closed as duplicate:", note["description"])


class HandleTest(unittest.TestCase):
    def setUp(self):
        self.movidesk = FakeMovidesk()

    def handle(self, event_name, event, github, config=CONFIG):
        push.handle(event_name, event, github, self.movidesk, config)

    def test_opened_issue_creates_a_ticket_and_comments_the_link(self):
        github = FakeGitHub()

        self.handle(
            "issues", {"action": "opened", "issue": make_issue()}, github
        )

        self.assertEqual(len(self.movidesk.created), 1)
        self.assertEqual(self.movidesk.patches, [])
        self.assertEqual(push.find_ticket(github.comments(9)), 501)

    def test_linked_issue_does_not_get_another_ticket(self):
        github = FakeGitHub({9: [linked_comment(77)]})

        self.handle(
            "issues", {"action": "opened", "issue": make_issue()}, github
        )

        self.assertEqual(self.movidesk.created, [])

    def test_reads_links_written_by_previous_versions(self):
        legacy = {
            "body": "Ticket no Movidesk: #77\n\n<!-- movidesk:77 -->",
            "user": {"login": "github-actions[bot]"},
        }
        github = FakeGitHub({9: [legacy]})

        self.handle(
            "issues", {"action": "reopened", "issue": make_issue()}, github
        )

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(self.movidesk.patches[0][0], 77)
        self.assertEqual(
            push.find_milestone_ticket(make_milestone(ticket_id=40)), 40
        )

    def test_comment_becomes_an_internal_action(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        comment = {
            "body": "Starting tomorrow.",
            "html_url": "https://github.com/acme/app/issues/9#c1",
            "user": {"login": "octocat", "type": "User"},
        }

        self.handle(
            "issue_comment",
            {"action": "created", "issue": make_issue(), "comment": comment},
            github,
        )

        ticket_id, payload = self.movidesk.patches[0]
        self.assertEqual(ticket_id, 77)
        action = payload["actions"][0]
        self.assertEqual(action["type"], push.INTERNAL)
        self.assertIn("octocat", action["description"])
        self.assertIn("Starting tomorrow.", action["description"])
        self.assertNotIn("status", payload)

    def test_ignores_bot_comments(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        comment = {
            "body": "Movidesk ticket",
            "html_url": "https://github.com/acme/app/issues/9#c2",
            "user": {"login": push.BOT_LOGIN, "type": "Bot"},
        }

        self.handle(
            "issue_comment",
            {"action": "created", "issue": make_issue(), "comment": comment},
            github,
        )

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(self.movidesk.patches, [])

    def test_ignores_pull_request_comments(self):
        github = FakeGitHub()
        issue = make_issue(pull_request={"url": "https://api.github.com/x"})
        comment = {
            "body": "LGTM",
            "html_url": "https://github.com/acme/app/pull/9#c3",
            "user": {"login": "octocat", "type": "User"},
        }

        self.handle(
            "issue_comment",
            {"action": "created", "issue": issue, "comment": comment},
            github,
        )

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(self.movidesk.patches, [])

    def test_edited_title_updates_the_subject(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        event = {
            "action": "edited",
            "issue": make_issue(title="User files"),
            "changes": {"title": {"from": "File storage"}},
        }

        self.handle("issues", event, github)

        self.assertEqual(
            self.movidesk.patches, [(77, {"subject": "app #9: User files"})]
        )

    def test_edited_body_does_not_change_the_ticket(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        event = {
            "action": "edited",
            "issue": make_issue(),
            "changes": {"body": {"from": "before"}},
        }

        self.handle("issues", event, github)

        self.assertEqual(self.movidesk.patches, [])

    def test_new_label_updates_the_tags(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        issue = make_issue(labels=["infra", "bug"])
        event = {
            "action": "labeled",
            "issue": issue,
            "label": {"name": "infra"},
        }

        self.handle("issues", event, github)

        self.assertEqual(
            self.movidesk.patches, [(77, {"tags": ["bug", "infra"]})]
        )

    def test_bug_label_added_later_moves_the_ticket(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        issue = make_issue(labels=["bug", "infra"])
        event = {"action": "labeled", "issue": issue, "label": {"name": "bug"}}

        self.handle("issues", event, github)

        self.assertEqual(
            self.movidesk.patches,
            [
                (
                    77,
                    {
                        "tags": ["bug", "infra"],
                        "serviceFirstLevelId": 2002,
                        "category": "Incident",
                        "urgency": "Urgent",
                    },
                )
            ],
        )

    def test_bug_label_removed_only_updates_the_tags(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        event = {
            "action": "unlabeled",
            "issue": make_issue(labels=["infra"]),
            "label": {"name": "bug"},
        }

        self.handle("issues", event, github)

        self.assertEqual(self.movidesk.patches, [(77, {"tags": ["infra"]})])

    def test_without_labels_the_ticket_has_no_tags(self):
        github = FakeGitHub({9: [linked_comment(77)]})

        self.handle(
            "issues", {"action": "unlabeled", "issue": make_issue()}, github
        )

        self.assertEqual(self.movidesk.patches, [(77, {"tags": []})])

    def test_label_without_ticket_does_not_create_one(self):
        github = FakeGitHub()
        issue = make_issue(labels=["bug"])

        self.handle("issues", {"action": "labeled", "issue": issue}, github)

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(self.movidesk.patches, [])

    def test_closed_as_completed_resolves_with_a_public_action(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        issue = make_issue(state="closed", state_reason="completed")

        self.handle("issues", {"action": "closed", "issue": issue}, github)

        ticket_id, payload = self.movidesk.patches[0]
        self.assertEqual(ticket_id, 77)
        self.assertEqual(payload["status"], "Resolved")
        self.assertIsNone(payload["justification"])
        self.assertEqual(payload["actions"][0]["type"], push.PUBLIC)

    def test_closed_as_not_planned_closes_with_an_internal_action(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        issue = make_issue(state="closed", state_reason="not_planned")

        self.handle("issues", {"action": "closed", "issue": issue}, github)

        _, payload = self.movidesk.patches[0]
        self.assertEqual(payload["status"], "Closed")
        self.assertIsNone(payload["justification"])
        action = payload["actions"][0]
        self.assertEqual(action["type"], push.INTERNAL)
        self.assertIn("not planned", action["description"])

    def test_reopened_goes_back_to_new(self):
        github = FakeGitHub({9: [linked_comment(77)]})

        self.handle(
            "issues", {"action": "reopened", "issue": make_issue()}, github
        )

        _, payload = self.movidesk.patches[0]
        self.assertEqual(payload["status"], "Backlog")
        self.assertIsNone(payload["justification"])
        self.assertEqual(payload["actions"][0]["type"], push.INTERNAL)

    def test_issue_without_ticket_gets_one_on_the_first_event(self):
        github = FakeGitHub()
        issue = make_issue(state="closed", state_reason="completed")

        self.handle("issues", {"action": "closed", "issue": issue}, github)

        self.assertEqual(len(self.movidesk.created), 1)
        self.assertEqual(self.movidesk.patches[0][0], 501)
        self.assertEqual(self.movidesk.patches[0][1]["status"], "Resolved")

    def test_issue_in_a_milestone_is_born_as_its_child(self):
        github = FakeGitHub()
        issue = make_issue(milestone=make_milestone(ticket_id=40))

        self.handle("issues", {"action": "opened", "issue": issue}, github)

        self.assertEqual(len(self.movidesk.created), 1)
        self.assertEqual(
            self.movidesk.patches, [(501, {"parentTickets": [{"id": 40}]})]
        )

    def test_milestone_without_ticket_gets_one_before_the_issue(self):
        github = FakeGitHub()
        issue = make_issue(milestone=make_milestone())

        self.handle("issues", {"action": "opened", "issue": issue}, github)

        parent, child = self.movidesk.created
        self.assertEqual(parent["tags"], ["milestone"])
        self.assertTrue(child["subject"].startswith("app #9:"))
        self.assertIn("<!-- movidesk:501 -->", github.descriptions[3])
        self.assertEqual(
            self.movidesk.patches, [(502, {"parentTickets": [{"id": 501}]})]
        )

    def test_issues_opened_together_share_the_milestone_ticket(self):
        # Each event carries the milestone as it was when the issue was
        # opened, before any run had written the marker.
        github = FakeGitHub()
        for number in (9, 10):
            issue = make_issue(number, milestone=make_milestone())
            self.handle("issues", {"action": "opened", "issue": issue}, github)

        subjects = [payload["subject"] for payload in self.movidesk.created]
        self.assertEqual(
            subjects,
            ["app: M2 · Dashboard", "app #9: File storage"]
            + ["app #10: File storage"],
        )
        parents = [patch for _, patch in self.movidesk.patches]
        self.assertEqual(parents, [{"parentTickets": [{"id": 501}]}] * 2)

    def test_milestoned_links_the_existing_ticket(self):
        github = FakeGitHub({9: [linked_comment(77)]})
        issue = make_issue(milestone=make_milestone(ticket_id=40))

        self.handle("issues", {"action": "milestoned", "issue": issue}, github)

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(
            self.movidesk.patches, [(77, {"parentTickets": [{"id": 40}]})]
        )

    def test_milestoned_without_ticket_does_not_create_one(self):
        github = FakeGitHub()
        issue = make_issue(milestone=make_milestone(ticket_id=40))

        self.handle("issues", {"action": "milestoned", "issue": issue}, github)

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(self.movidesk.patches, [])

    def test_manual_run_creates_only_the_missing_tickets(self):
        issues = [make_issue(9), make_issue(11), make_issue(12)]
        github = FakeGitHub({11: [linked_comment(77)]}, issues=issues)

        push.handle(
            "workflow_dispatch",
            {},
            github,
            self.movidesk,
            CONFIG,
            pause=lambda: None,
        )

        subjects = [p["subject"] for p in self.movidesk.created]
        self.assertEqual(len(subjects), 2)
        self.assertTrue(subjects[0].startswith("app #9:"))
        self.assertTrue(subjects[1].startswith("app #12:"))
        self.assertEqual(push.find_ticket(github.comments(12)), 502)

    def test_manual_run_creates_milestones_and_links_children(self):
        done = make_milestone(1, title="M0 · Foundation", state="closed")
        open_one = make_milestone(3)
        linked = make_milestone(4, ticket_id=60, title="M3 · Queues")
        issues = [
            make_issue(9, milestone=open_one),
            make_issue(10, milestone=linked),
            make_issue(11),
        ]
        github = FakeGitHub(
            {9: [linked_comment(77)], 10: [linked_comment(78)]},
            issues=issues,
            milestones=[done, open_one, linked],
        )

        push.handle(
            "workflow_dispatch",
            {},
            github,
            self.movidesk,
            CONFIG,
            pause=lambda: None,
        )

        subjects = [p["subject"] for p in self.movidesk.created]
        self.assertEqual(
            subjects,
            [
                "app: M0 · Foundation",
                "app: M2 · Dashboard",
                "app #11: File storage",
            ],
        )
        self.assertIn(
            (501, "Resolved"),
            [
                (ticket, patch.get("status"))
                for ticket, patch in self.movidesk.patches
            ],
        )
        self.assertIn(
            (77, {"parentTickets": [{"id": 502}]}), self.movidesk.patches
        )
        self.assertIn(
            (78, {"parentTickets": [{"id": 60}]}), self.movidesk.patches
        )
        self.assertNotIn(503, [ticket for ticket, _ in self.movidesk.patches])


class MilestoneTest(unittest.TestCase):
    def setUp(self):
        self.movidesk = FakeMovidesk()

    def handle(self, kind, milestone, github, **extra):
        event = {"action": kind, "milestone": milestone, **extra}
        push.handle("milestone", event, github, self.movidesk, CONFIG)

    def test_created_milestone_opens_a_parent_ticket(self):
        github = FakeGitHub()

        self.handle("created", make_milestone(), github)

        payload = self.movidesk.created[0]
        self.assertEqual(payload["subject"], "app: M2 · Dashboard")
        self.assertEqual(payload["tags"], ["milestone"])
        self.assertEqual(payload["status"], "Backlog")
        self.assertEqual(payload["serviceFirstLevelId"], 1001)
        self.assertNotIn("sequence", payload)
        self.assertIn(
            "Dashboard screens.", payload["actions"][0]["description"]
        )
        self.assertEqual(
            github.descriptions[3],
            "Dashboard screens.\n\n<!-- movidesk:501 -->",
        )

    def test_milestone_with_ticket_does_not_get_another(self):
        self.handle("created", make_milestone(ticket_id=40), FakeGitHub())

        self.assertEqual(self.movidesk.created, [])

    def test_edited_title_updates_the_subject(self):
        self.handle(
            "edited",
            make_milestone(ticket_id=40, title="M2 · Screens"),
            FakeGitHub(),
            changes={"title": {"from": "M2"}},
        )

        self.assertEqual(
            self.movidesk.patches, [(40, {"subject": "app: M2 · Screens"})]
        )

    def test_closed_resolves_with_a_public_action(self):
        self.handle(
            "closed",
            make_milestone(ticket_id=40, state="closed"),
            FakeGitHub(),
        )

        ticket_id, payload = self.movidesk.patches[0]
        self.assertEqual(ticket_id, 40)
        self.assertEqual(payload["status"], "Resolved")
        self.assertEqual(payload["actions"][0]["type"], push.PUBLIC)

    def test_reopened_goes_back_to_new(self):
        self.handle("opened", make_milestone(ticket_id=40), FakeGitHub())

        _, payload = self.movidesk.patches[0]
        self.assertEqual(payload["status"], "Backlog")
        self.assertEqual(payload["actions"][0]["type"], push.INTERNAL)

    def test_deleted_closes_the_ticket(self):
        self.handle("deleted", make_milestone(ticket_id=40), FakeGitHub())

        _, payload = self.movidesk.patches[0]
        self.assertEqual(payload["status"], "Closed")

    def test_deleted_without_ticket_does_nothing(self):
        self.handle("deleted", make_milestone(), FakeGitHub())

        self.assertEqual(self.movidesk.created, [])
        self.assertEqual(self.movidesk.patches, [])


class FindTicketTest(unittest.TestCase):
    def test_only_markers_written_by_the_bot_count(self):
        forged = {
            "body": push.link_comment(1, CONFIG),
            "user": {"login": "someone"},
        }

        self.assertIsNone(push.find_ticket([forged]))
        self.assertEqual(push.find_ticket([forged, linked_comment(2)]), 2)

    def test_bot_comment_quoting_a_marker_is_not_a_link(self):
        # Another workflow, or a Movidesk action brought back to the issue,
        # may quote a marker inside a longer bot comment.
        quoted = {
            "body": "> Ticket no Movidesk: #1\n>\n> <!-- movidesk:1 -->",
            "user": {"login": push.BOT_LOGIN},
        }
        trailing = {
            "body": push.link_comment(1, CONFIG) + "\n\nmore text",
            "user": {"login": push.BOT_LOGIN},
        }
        mismatched = {
            "body": "Movidesk ticket: #2\n\n<!-- movidesk:1 -->",
            "user": {"login": push.BOT_LOGIN},
        }

        for comment in (quoted, trailing, mismatched):
            with self.subTest(body=comment["body"]):
                self.assertIsNone(push.find_ticket([comment]))
        self.assertEqual(
            push.find_ticket([quoted, trailing, linked_comment(3)]), 3
        )

    def test_link_comment_with_windows_line_breaks(self):
        comment = {
            "body": "Movidesk ticket: #4\r\n\r\n<!-- movidesk:4 -->",
            "user": {"login": push.BOT_LOGIN},
        }

        self.assertEqual(push.find_ticket([comment]), 4)


if __name__ == "__main__":
    unittest.main()
