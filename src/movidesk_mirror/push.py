"""GitHub events to Movidesk tickets: the push side of the mirror.

Each issue gets a ticket, so support can follow development work without
opening GitHub. Each milestone gets a parent ticket, and the tickets of
its issues become its children.

The link lives in a comment written by the bot on the issue, with the
ticket number in a hidden marker; for a milestone, the marker goes at the
end of its description. A manual run (workflow_dispatch) creates the
tickets that are missing and links the open issues to their milestones.
"""

import re
import time

from movidesk_mirror.markdown_html import to_html
from movidesk_mirror.messages import text

BOT_LOGIN = "github-actions[bot]"
MARKER = re.compile(r"<!-- movidesk:(\d+) -->")
# The whole link comment: one visible line ending in "#<ticket>" and the
# marker with the same ticket, in any language.
LINK = re.compile(r"[^\n]*#(\d+)\n\n<!-- movidesk:\1 -->")
MILESTONE_TAG = "milestone"

# Movidesk action types: internal actions are visible only to the team,
# public ones also to the requester.
INTERNAL = 1
PUBLIC = 2

# The Movidesk API accepts 10 requests per minute. A manual run pauses
# between items to stay under it.
BACKFILL_PAUSE_SECONDS = 7


def say(config, key, **values):
    return text(config.language, key, **values)


def subject(issue, config):
    return f"{config.subject_prefix} #{issue['number']}: {issue['title']}"


def milestone_subject(milestone, config):
    return f"{config.subject_prefix}: {milestone['title']}"


def action(kind, markdown, config):
    return {
        "type": kind,
        # Movidesk renders the action as HTML; GitHub text is Markdown.
        "description": to_html(markdown),
        "createdBy": {"id": config.person_id},
    }


def tags(issue):
    """Ticket tags are the issue labels, with the same names."""
    return sorted(label["name"] for label in issue["labels"])


def classification(service_id, category, urgency):
    """Service, category and urgency; empty values are left out, so
    Movidesk applies its own defaults."""
    fields = {"serviceFirstLevelId": service_id}
    if category:
        fields["category"] = category
    if urgency:
        fields["urgency"] = urgency
    return fields


def regular_fields(config):
    return classification(config.service_id, config.category, config.urgency)


def bug_fields(config):
    return classification(
        config.bug_service_id, config.bug_category, config.bug_urgency
    )


def opening(kind, note, config):
    """Fields shared by the issue and milestone tickets."""
    person = {"id": config.person_id}
    return {
        "type": PUBLIC,
        "status": config.status_new,
        "ownerTeam": config.team,
        "owner": person,
        "createdBy": person,
        "clients": [person],
        "actions": [action(kind, note, config)],
    }


def ticket_payload(issue, config):
    """The new ticket, in the service that matches the kind of issue."""
    is_bug = config.bug_label in tags(issue)
    note = say(
        config,
        "issue_opened",
        number=issue["number"],
        login=issue["user"]["login"],
        url=issue["html_url"],
        body=issue["body"] or say(config, "no_description"),
    )
    return {
        **opening(INTERNAL, note, config),
        **(bug_fields(config) if is_bug else regular_fields(config)),
        "subject": subject(issue, config),
        # The Movidesk "Sequence" field keeps the issue number.
        "sequence": issue["number"],
        "tags": tags(issue),
    }


def link_comment(ticket_id, config):
    link = say(config, "ticket_link", ticket=ticket_id)
    return f"{link}\n\n<!-- movidesk:{ticket_id} -->"


def milestone_payload(milestone, config):
    """The parent ticket of a milestone, which groups its issues."""
    note = say(
        config,
        "milestone_created",
        title=milestone["title"],
        url=milestone["html_url"],
        description=milestone["description"] or say(config, "no_description"),
    )
    return {
        **opening(INTERNAL, note, config),
        **regular_fields(config),
        "subject": milestone_subject(milestone, config),
        "tags": [MILESTONE_TAG],
    }


def find_milestone_ticket(milestone):
    """The ticket of a milestone, read from the marker in its description.

    Milestones have no comments, so the link lives in the description,
    which only people with write access to the repository can edit.
    """
    match = MARKER.search(milestone.get("description") or "")
    return int(match.group(1)) if match else None


def ensure_milestone_ticket(milestone, github, movidesk, config):
    """The ticket of a milestone, created if it does not have one.

    The event carries the milestone as it was when it happened. Another
    run may have created the ticket since then, so the milestone is read
    again before creating one. Two runs at the same time can still create
    two tickets: the workflow must run one event at a time.
    """
    ticket_id = find_milestone_ticket(milestone)
    if ticket_id is None:
        milestone = github.milestone(milestone["number"])
        ticket_id = find_milestone_ticket(milestone)
    if ticket_id is None:
        ticket_id = movidesk.create(milestone_payload(milestone, config))
        description = (milestone["description"] or "").rstrip()
        marker = f"<!-- movidesk:{ticket_id} -->"
        github.set_milestone_description(
            milestone["number"],
            f"{description}\n\n{marker}" if description else marker,
        )
        print(f"Milestone {milestone['title']}: ticket {ticket_id} created.")
    return ticket_id


def link_parent(ticket_id, parent_id, movidesk):
    """Link an issue ticket to its milestone ticket; repeating is safe."""
    movidesk.patch(ticket_id, {"parentTickets": [{"id": parent_id}]})


def find_ticket(comments):
    """The ticket of an issue, read from the bot comment.

    Only a bot comment that is exactly a link comment counts. Anyone can
    comment the same text, and other workflows or Movidesk actions brought
    back by the bot may quote a marker; none of them may point the issue
    to another ticket.
    """
    for comment in comments:
        if comment["user"]["login"] != BOT_LOGIN:
            continue
        body = (comment["body"] or "").replace("\r\n", "\n").strip()
        match = LINK.fullmatch(body)
        if match:
            return int(match.group(1))
    return None


def create_ticket(issue, github, movidesk, config):
    ticket_id = movidesk.create(ticket_payload(issue, config))
    github.comment(issue["number"], link_comment(ticket_id, config))
    print(f"Issue #{issue['number']}: ticket {ticket_id} created.")
    return ticket_id


def ensure_ticket(issue, github, movidesk, config):
    """The ticket of an issue, created if it does not have one."""
    ticket_id = find_ticket(github.comments(issue["number"]))
    if ticket_id is None:
        parent_id = None
        if issue.get("milestone"):
            parent_id = ensure_milestone_ticket(
                issue["milestone"], github, movidesk, config
            )
        ticket_id = create_ticket(issue, github, movidesk, config)
        if parent_id is not None:
            link_parent(ticket_id, parent_id, movidesk)
    return ticket_id


def change_status(status, note):
    # Movidesk requires "justification" on every status change, even empty.
    return {"status": status, "justification": None, "actions": [note]}


def closing_update(issue, config):
    url = issue["html_url"]
    if issue["state_reason"] == "completed":
        note = action(PUBLIC, say(config, "issue_completed", url=url), config)
        return change_status(config.status_resolved, note)
    key = {
        "not_planned": "reason_not_planned",
        "duplicate": "reason_duplicate",
    }.get(issue["state_reason"], "reason_other")
    message = say(config, "issue_closed_as", reason=say(config, key), url=url)
    note = action(INTERNAL, message, config)
    return change_status(config.status_closed, note)


def handle_milestone(event, github, movidesk, config):
    """Bring to the parent ticket what the event changed in a milestone."""
    milestone = event["milestone"]
    kind = event["action"]
    url = milestone["html_url"]
    if kind == "deleted":
        ticket_id = find_milestone_ticket(milestone)
        if ticket_id is not None:
            message = say(config, "milestone_deleted", url=url)
            note = action(INTERNAL, message, config)
            movidesk.patch(
                ticket_id, change_status(config.status_closed, note)
            )
        return

    ticket_id = ensure_milestone_ticket(milestone, github, movidesk, config)
    if kind == "edited" and "title" in event.get("changes", {}):
        movidesk.patch(
            ticket_id, {"subject": milestone_subject(milestone, config)}
        )
    elif kind == "closed":
        message = say(config, "milestone_completed", url=url)
        note = action(PUBLIC, message, config)
        movidesk.patch(ticket_id, change_status(config.status_resolved, note))
    elif kind == "opened":
        # For milestones, "opened" means reopened.
        message = say(config, "milestone_reopened", url=url)
        note = action(INTERNAL, message, config)
        movidesk.patch(ticket_id, change_status(config.status_new, note))


def backfill(github, movidesk, config, pause=None):
    """Create the missing tickets and link the issues to the milestones.

    Milestones come first, so issue tickets are born as children. Closed
    milestones get their ticket and go straight to resolved. Linking again
    to the same parent does not duplicate anything, so every open issue is
    linked again.
    """
    pause = pause or (lambda: time.sleep(BACKFILL_PAUSE_SECONDS))
    parents = {}
    for milestone in github.milestones():
        ticket_id = find_milestone_ticket(milestone)
        if ticket_id is None:
            ticket_id = ensure_milestone_ticket(
                milestone, github, movidesk, config
            )
            if milestone["state"] == "closed":
                message = say(
                    config, "milestone_already_done", url=milestone["html_url"]
                )
                note = action(INTERNAL, message, config)
                movidesk.patch(
                    ticket_id, change_status(config.status_resolved, note)
                )
            pause()
        parents[milestone["number"]] = ticket_id

    for issue in github.open_issues():
        ticket_id = find_ticket(github.comments(issue["number"]))
        if ticket_id is None:
            # Without a milestone the ticket is standalone; with one, the
            # parent already exists and is linked right below.
            ticket_id = create_ticket(issue, github, movidesk, config)
        if issue.get("milestone"):
            link_parent(
                ticket_id, parents[issue["milestone"]["number"]], movidesk
            )
        pause()


def handle_comment(event, github, movidesk, config):
    comment = event["comment"]
    if comment["user"].get("type") == "Bot":
        return
    ticket_id = ensure_ticket(event["issue"], github, movidesk, config)
    message = say(
        config,
        "comment",
        login=comment["user"]["login"],
        url=comment["html_url"],
        body=comment["body"],
    )
    movidesk.patch(ticket_id, {"actions": [action(INTERNAL, message, config)]})


def handle_labels(event, ticket_id, movidesk, config):
    issue = event["issue"]
    update = {"tags": tags(issue)}
    # A bug found later moves the ticket to the incident classification.
    # Removing the label does not move it back: the ticket stays where the
    # team left it.
    label = (event.get("label") or {}).get("name")
    if event["action"] == "labeled" and label == config.bug_label:
        update.update(bug_fields(config))
    movidesk.patch(ticket_id, update)


def handle(event_name, event, github, movidesk, config, pause=None):
    """Bring to the ticket what the event changed in the issue."""
    if event_name == "workflow_dispatch":
        backfill(github, movidesk, config, pause)
        return

    if event_name == "milestone":
        handle_milestone(event, github, movidesk, config)
        return

    issue = event["issue"]
    if "pull_request" in issue:
        return

    if event_name == "issue_comment":
        handle_comment(event, github, movidesk, config)
        return

    kind = event["action"]
    if kind in ("labeled", "unlabeled", "milestoned"):
        # These arrive together with "opened" when an issue is born with
        # labels or a milestone. "opened" creates the ticket with both, so
        # here only a ticket that already exists is updated.
        ticket_id = find_ticket(github.comments(issue["number"]))
        if ticket_id is None:
            return
        if kind == "milestoned":
            parent_id = ensure_milestone_ticket(
                issue["milestone"], github, movidesk, config
            )
            link_parent(ticket_id, parent_id, movidesk)
        else:
            handle_labels(event, ticket_id, movidesk, config)
        return

    ticket_id = ensure_ticket(issue, github, movidesk, config)
    if kind == "edited" and "title" in event.get("changes", {}):
        movidesk.patch(ticket_id, {"subject": subject(issue, config)})
    elif kind == "closed":
        movidesk.patch(ticket_id, closing_update(issue, config))
    elif kind == "reopened":
        message = say(config, "issue_reopened", url=issue["html_url"])
        note = action(INTERNAL, message, config)
        movidesk.patch(ticket_id, change_status(config.status_new, note))
