import unittest
from dataclasses import replace
from datetime import UTC, datetime

from movidesk_mirror import pull, push
from movidesk_mirror.api import ApiError
from movidesk_mirror.config import PullConfig
from tests.test_push import CONFIG as PUSH_CONFIG

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
CONFIG = PullConfig(
    lookback_hours=48, include_internal_actions=True, language="en"
)


def bot_comment(body):
    return {"body": body, "user": {"login": push.BOT_LOGIN}}


def make_ticket(ticket_id=77, sequence=9, **extra):
    ticket = {
        "id": ticket_id,
        "sequence": sequence,
        "baseStatus": "New",
        "status": "Backlog",
        "tags": ["enhancement"],
        "actions": [],
        "statusHistories": [
            {"status": "Backlog", "changedDate": "2026-12-12T10:00:00.1234567"}
        ],
    }
    ticket.update(extra)
    return ticket


def make_action(action_id, origin=2, kind=push.INTERNAL, text="Answered."):
    return {
        "id": action_id,
        "type": kind,
        "origin": origin,
        "description": text,
        "createdBy": {"businessName": "Jane Support"},
    }


def resolved_at(date, base="Resolved", status="Resolved"):
    return {
        "baseStatus": base,
        "status": status,
        "statusHistories": [
            {"status": "Backlog", "changedDate": "2026-12-12T08:00:00"},
            {"status": status, "changedDate": date},
        ],
    }


class FakeGitHub:
    def __init__(self, issues=None, comments=None, milestones=(), events=None):
        self.issues = issues or {}
        self.comments_by_issue = comments or {}
        self.milestone_list = list(milestones)
        self.events = events or {}
        self.states = []
        self.milestone_states = []

    def issue(self, number):
        return self.issues[number]

    def comments(self, number):
        if number not in self.issues:
            raise ApiError("GET /issues: HTTP 404", status=404)
        return self.comments_by_issue.get(number, [])

    def comment(self, number, body):
        self.comments_by_issue.setdefault(number, []).append(bot_comment(body))

    def last_reopened(self, number):
        return self.events.get(number)

    def set_issue_state(self, number, state, reason=None):
        self.states.append((number, state, reason))

    def milestones(self):
        return self.milestone_list

    def set_milestone_state(self, number, state):
        self.milestone_states.append((number, state))


class FakeMovidesk:
    def __init__(self, tickets):
        self.tickets = tickets
        self.since = None

    def updated_since(self, since):
        self.since = since
        return self.tickets


def open_issue(number=9, **extra):
    issue = {
        "number": number,
        "state": "open",
        "created_at": "2026-12-12T09:00:00Z",
        "closed_at": None,
    }
    issue.update(extra)
    return issue


def linked(ticket_id=77):
    return [bot_comment(push.link_comment(ticket_id, PUSH_CONFIG))]


def run(github, tickets, config=CONFIG):
    movidesk = FakeMovidesk(tickets)
    pull.run(github, movidesk, config, NOW)
    return movidesk


def posted(github, number=9):
    """What the run commented, after the link comment."""
    return [c["body"] for c in github.comments(number)[1:]]


class ActionsTest(unittest.TestCase):
    def test_reads_the_lookback_window(self):
        movidesk = run(FakeGitHub(), [])

        self.assertEqual(
            movidesk.since, datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
        )

        movidesk = run(FakeGitHub(), [], replace(CONFIG, lookback_hours=6))

        self.assertEqual(
            movidesk.since, datetime(2026, 12, 12, 6, 0, tzinfo=UTC)
        )

    def test_actions_become_comments(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(
            actions=[
                make_action(2, kind=push.INTERNAL, text="Internal note."),
                make_action(3, kind=push.PUBLIC, text="Reply to the client."),
            ]
        )

        run(github, [ticket])

        internal, public = posted(github)
        self.assertIn("**Jane Support** on Movidesk", internal)
        self.assertIn("internal action on ticket #77", internal)
        self.assertIn("> Internal note.", internal)
        self.assertTrue(internal.endswith("<!-- movidesk-action:77:2 -->"))
        self.assertIn("public action", public)
        self.assertTrue(public.endswith("<!-- movidesk-action:77:3 -->"))

    def test_internal_actions_are_skipped_by_default(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(
            actions=[
                make_action(2, kind=push.INTERNAL),
                make_action(3, kind=push.PUBLIC),
            ]
        )
        config = replace(CONFIG, include_internal_actions=False)

        run(github, [ticket], config)

        (comment,) = posted(github)
        self.assertIn("movidesk-action:77:3", comment)

    def test_mentions_in_movidesk_text_do_not_notify(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        action = make_action(2, text="Ping @octocat\nand @@hubot.")
        action["createdBy"]["businessName"] = "Jane @admins"

        run(github, [make_ticket(actions=[action])])

        (comment,) = posted(github)
        self.assertNotRegex(comment, r"@\w")
        self.assertIn("> Ping @\u200boctocat", comment)
        self.assertIn("**Jane @\u200badmins**", comment)

    def test_character_references_stay_literal(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        text = "&#64;a &#x40;b &commat;c &amp;#64;d R&D"

        run(github, [make_ticket(actions=[make_action(2, text=text)])])

        (comment,) = posted(github)
        self.assertIn(
            "> &amp;#64;a &amp;#x40;b &amp;commat;c &amp;amp;#64;d R&amp;D",
            comment,
        )

    def test_author_name_stays_on_one_line(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        action = make_action(2)
        action["createdBy"]["businessName"] = "Jane\n\n# Heading\r\n"

        run(github, [make_ticket(actions=[action])])

        (comment,) = posted(github)
        self.assertTrue(comment.startswith("**Jane # Heading** on Movidesk"))

    def test_two_runs_do_not_repeat_a_comment(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(actions=[make_action(2)])

        run(github, [ticket])
        run(github, [ticket])

        self.assertEqual(len(posted(github)), 1)

    def test_actions_of_the_mirror_do_not_come_back(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(
            actions=[make_action(1, origin=pull.API_ORIGIN), make_action(2)]
        )

        run(github, [ticket])

        (comment,) = posted(github)
        self.assertIn("movidesk-action:77:2", comment)

    def test_deleted_actions_are_skipped(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        deleted = {**make_action(2), "isDeleted": True}

        run(github, [make_ticket(actions=[deleted, make_action(3)])])

        (comment,) = posted(github)
        self.assertIn("movidesk-action:77:3", comment)

    def test_empty_action_is_not_commented(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})

        run(github, [make_ticket(actions=[make_action(2, text=" ")])])

        self.assertEqual(posted(github), [])

    def test_marker_from_someone_else_does_not_count(self):
        forged = {
            "body": "<!-- movidesk-action:77:2 -->",
            "user": {"login": "someone"},
        }
        github = FakeGitHub({9: open_issue()}, {9: linked() + [forged]})

        run(github, [make_ticket(actions=[make_action(2)])])

        self.assertEqual(len(github.comments(9)), 3)

    def test_marker_quoted_in_an_action_does_not_count(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        quoting = make_action(2, text="See <!-- movidesk-action:77:3 -->")

        run(github, [make_ticket(actions=[quoting])])
        run(github, [make_ticket(actions=[quoting, make_action(3)])])

        first, second = posted(github)
        self.assertTrue(first.endswith("<!-- movidesk-action:77:2 -->"))
        self.assertTrue(second.endswith("<!-- movidesk-action:77:3 -->"))

    def test_ticket_outside_the_mirror_is_ignored(self):
        github = FakeGitHub({9: open_issue()}, {9: linked(ticket_id=500)})
        ticket = make_ticket(
            actions=[make_action(2)], **resolved_at("2026-12-12T11:50:00")
        )

        run(github, [ticket])

        self.assertEqual(posted(github), [])
        self.assertEqual(github.states, [])

    def test_sequence_without_issue_is_ignored(self):
        github = FakeGitHub()

        run(github, [make_ticket(sequence=1320)])

        self.assertEqual(github.states, [])

    def test_ticket_without_sequence_is_ignored(self):
        github = FakeGitHub()

        run(github, [make_ticket(sequence=None)])

        self.assertEqual(github.states, [])


class StatusTest(unittest.TestCase):
    def test_resolved_ticket_closes_the_issue(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(**resolved_at("2026-12-12T11:50:00.5"))

        run(github, [ticket])

        self.assertEqual(github.states, [(9, "closed", "completed")])
        self.assertEqual(
            posted(github),
            ["Issue closed. By ticket #77 on Movidesk (Resolved)."],
        )

    def test_canceled_ticket_closes_as_not_planned(self):
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(
            **resolved_at("2026-12-12T11:50:00", "Canceled", "Canceled")
        )

        run(github, [ticket])

        self.assertEqual(github.states, [(9, "closed", "not_planned")])

    def test_issue_reopened_later_is_not_closed_again(self):
        github = FakeGitHub(
            {9: open_issue()},
            {9: linked()},
            events={9: "2026-12-12T11:55:00Z"},
        )
        ticket = make_ticket(**resolved_at("2026-12-12T11:50:00"))

        run(github, [ticket])

        self.assertEqual(github.states, [])

    def test_reopened_ticket_reopens_the_issue(self):
        closed = open_issue(state="closed", closed_at="2026-12-12T11:00:00Z")
        github = FakeGitHub({9: closed}, {9: linked()})
        ticket = make_ticket(
            statusHistories=[
                {"status": "Resolved", "changedDate": "2026-12-12T10:59:00"},
                {"status": "Backlog", "changedDate": "2026-12-12T11:40:00"},
            ]
        )

        run(github, [ticket])

        self.assertEqual(github.states, [(9, "open", None)])
        self.assertEqual(
            posted(github),
            ["Issue reopened. By ticket #77 on Movidesk (Backlog)."],
        )

    def test_issue_closed_later_is_not_reopened(self):
        closed = open_issue(state="closed", closed_at="2026-12-12T11:45:00Z")
        github = FakeGitHub({9: closed}, {9: linked()})
        ticket = make_ticket(
            statusHistories=[
                {"status": "Backlog", "changedDate": "2026-12-12T11:40:00"}
            ]
        )

        run(github, [ticket])

        self.assertEqual(github.states, [])

    def test_same_state_on_both_sides_changes_nothing(self):
        closed = open_issue(state="closed", closed_at="2026-12-12T11:00:00Z")
        github = FakeGitHub({9: closed}, {9: linked()})
        ticket = make_ticket(**resolved_at("2026-12-12T11:00:05"))

        run(github, [ticket])

        self.assertEqual(github.states, [])
        self.assertEqual(posted(github), [])


class MilestoneTest(unittest.TestCase):
    def milestone(self, **extra):
        milestone = {
            "number": 3,
            "state": "open",
            "description": "Delivery.\n\n<!-- movidesk:363 -->",
            "updated_at": "2026-12-12T09:00:00Z",
            "closed_at": None,
        }
        milestone.update(extra)
        return milestone

    def ticket(self, **extra):
        return make_ticket(
            ticket_id=363, sequence=None, tags=["milestone"], **extra
        )

    def test_resolved_parent_ticket_closes_the_milestone(self):
        github = FakeGitHub(milestones=[self.milestone()])

        run(github, [self.ticket(**resolved_at("2026-12-12T11:50:00"))])

        self.assertEqual(github.milestone_states, [(3, "closed")])

    def test_reopened_parent_ticket_reopens_the_milestone(self):
        closed = self.milestone(
            state="closed", closed_at="2026-12-12T11:00:00Z"
        )
        github = FakeGitHub(milestones=[closed])
        ticket = self.ticket(
            statusHistories=[
                {"status": "Backlog", "changedDate": "2026-12-12T11:30:00"}
            ]
        )

        run(github, [ticket])

        self.assertEqual(github.milestone_states, [(3, "open")])

    def test_parent_ticket_actions_are_not_commented(self):
        github = FakeGitHub(milestones=[self.milestone()])

        run(github, [self.ticket(actions=[make_action(2)])])

        self.assertEqual(github.comments_by_issue, {})
        self.assertEqual(github.milestone_states, [])

    def test_milestone_tag_without_marker_is_ignored(self):
        github = FakeGitHub(milestones=[self.milestone(description="")])

        run(github, [self.ticket(**resolved_at("2026-12-12T11:50:00"))])

        self.assertEqual(github.milestone_states, [])


class PreviousVersionsTest(unittest.TestCase):
    """Repositories that used the original scripts keep their links."""

    def test_reads_links_written_by_previous_versions(self):
        legacy_link = bot_comment(
            "Ticket no Movidesk: #77\n\n<!-- movidesk:77 -->"
        )
        legacy_action = bot_comment(
            "**Jane Support** no Movidesk (ação interna no ticket #77):\n\n"
            "> Answered.\n\n<!-- movidesk-action:77:2 -->"
        )
        github = FakeGitHub(
            {9: open_issue()}, {9: [legacy_link, legacy_action]}
        )

        run(github, [make_ticket(actions=[make_action(2), make_action(3)])])

        (comment,) = posted(github)[1:]
        self.assertIn("movidesk-action:77:3", comment)

    def test_messages_pt_br_write_the_same_texts(self):
        config = replace(CONFIG, language="pt-BR")
        github = FakeGitHub({9: open_issue()}, {9: linked()})
        ticket = make_ticket(
            actions=[make_action(2)],
            **resolved_at("2026-12-12T11:50:00", status="RESOLVIDO"),
        )

        run(github, [ticket], config)

        self.assertEqual(
            posted(github),
            [
                "**Jane Support** no Movidesk (ação interna no ticket #77):"
                "\n\n> Answered.\n\n<!-- movidesk-action:77:2 -->",
                "Issue fechada. Pelo ticket #77 no Movidesk (RESOLVIDO).",
            ],
        )


class ParseTimeTest(unittest.TestCase):
    def test_movidesk_and_github_dates(self):
        self.assertEqual(
            pull.parse_time("2026-12-12T03:09:45.3713343"),
            datetime(2026, 12, 12, 3, 9, 45, 371334, tzinfo=UTC),
        )
        self.assertEqual(
            pull.parse_time("2026-12-12T03:09:45Z"),
            datetime(2026, 12, 12, 3, 9, 45, tzinfo=UTC),
        )


if __name__ == "__main__":
    unittest.main()
