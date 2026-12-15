"""Movidesk tickets to GitHub: the pull side of the mirror.

It runs on a schedule and reads the tickets changed in the last
`lookback-hours`. Actions written in Movidesk become issue comments, and
the ticket status closes or reopens the issue (or the milestone, for a
parent ticket).

Nothing is stored between runs. Each comment carries a marker with the
ticket and the action, and the marker is looked up before commenting, so
a window may overlap the previous run without repeating a comment.
"""

import re
from datetime import UTC, datetime, timedelta

from movidesk_mirror.api import ApiError
from movidesk_mirror.messages import text
from movidesk_mirror.push import (
    BOT_LOGIN,
    INTERNAL,
    MILESTONE_TAG,
    PUBLIC,
    find_milestone_ticket,
    find_ticket,
)

# Actions created by the mirror itself come with this origin (the API)
# and do not go back to GitHub.
API_ORIGIN = 9

CLOSED_BASES = {"Resolved", "Closed", "Canceled"}
# Only the marker that ends a bot comment counts: an action may quote
# another marker in its text.
ACTION_MARKER = re.compile(r"<!-- movidesk-action:(\d+):(\d+) -->\s*\Z")
ACTION_KINDS = {INTERNAL: "internal_action", PUBLIC: "public_action"}


def parse_time(value):
    """A Movidesk date (UTC, no offset, up to 7 decimals) or a GitHub one."""
    value = value.rstrip("Z")
    if "." in value:
        head, fraction = value.split(".")
        value = f"{head}.{fraction[:6]}"
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def last_status_change(ticket):
    dates = [h["changedDate"] for h in ticket.get("statusHistories") or []]
    return max(map(parse_time, dates)) if dates else None


def is_closed(ticket):
    return ticket["baseStatus"] in CLOSED_BASES


def posted_actions(comments):
    """The actions already brought to the issue, from the bot markers."""
    found = set()
    for comment in comments:
        if comment["user"]["login"] != BOT_LOGIN:
            continue
        match = ACTION_MARKER.search(comment["body"] or "")
        if match:
            found.add((int(match.group(1)), int(match.group(2))))
    return found


def defuse(value):
    """Movidesk text that cannot notify anyone on GitHub: a zero-width
    space after each @ keeps the text readable and stops the mention.
    Escaping & first keeps character references such as &#64; literal,
    so they cannot render as a new @."""
    return value.replace("&", "&amp;").replace("@", "@\u200b")


def action_comment(ticket_id, action, config):
    author = (action.get("createdBy") or {}).get("businessName") or "?"
    # One line, so a name cannot add headings or paragraphs to the comment.
    author = defuse(" ".join(author.split()))
    kind = text(config.language, ACTION_KINDS.get(action["type"], "action"))
    lines = defuse(action["description"].strip()).splitlines()
    quote = "\n".join(f"> {line}" for line in lines)
    body = text(
        config.language,
        "action_comment",
        author=author,
        kind=kind,
        ticket=ticket_id,
        quote=quote,
    )
    return f"{body}\n\n<!-- movidesk-action:{ticket_id}:{action['id']} -->"


def newer_than(changed, github_time):
    """The latest change wins: the ticket only changes GitHub if it
    changed afterwards."""
    return github_time is None or changed > parse_time(github_time)


def should_bring(action, config):
    if action["origin"] == API_ORIGIN or action.get("isDeleted"):
        return False
    if not (action.get("description") or "").strip():
        return False
    # Internal actions are meant for the support team only.
    return action["type"] != INTERNAL or config.include_internal_actions


def sync_issue(ticket, github, config):
    number = ticket["sequence"]
    try:
        comments = github.comments(number)
    except ApiError as error:
        if error.status == 404:
            return
        raise
    # Other tickets of the account may use the Sequence field too: only
    # the ticket the bot linked on the issue counts.
    if find_ticket(comments) != ticket["id"]:
        return

    posted = posted_actions(comments)
    for action in sorted(ticket.get("actions") or [], key=lambda a: a["id"]):
        if not should_bring(action, config):
            continue
        if (ticket["id"], action["id"]) in posted:
            continue
        github.comment(number, action_comment(ticket["id"], action, config))
        print(f"Ticket {ticket['id']}: action {action['id']} on #{number}.")

    changed = last_status_change(ticket)
    if changed is None:
        return
    issue = github.issue(number)
    values = {"ticket": ticket["id"], "status": ticket["status"]}
    if is_closed(ticket) and issue["state"] == "open":
        reopened = github.last_reopened(number) or issue["created_at"]
        if newer_than(changed, reopened):
            canceled = ticket["baseStatus"] == "Canceled"
            reason = "not_planned" if canceled else "completed"
            note = text(config.language, "issue_closed_by_ticket", **values)
            github.comment(number, note)
            github.set_issue_state(number, "closed", reason)
    elif not is_closed(ticket) and issue["state"] == "closed":
        if newer_than(changed, issue["closed_at"]):
            note = text(config.language, "issue_reopened_by_ticket", **values)
            github.comment(number, note)
            github.set_issue_state(number, "open")


def sync_milestone(ticket, milestone, github):
    changed = last_status_change(ticket)
    if changed is None:
        return
    if is_closed(ticket) and milestone["state"] == "open":
        if newer_than(changed, milestone["updated_at"]):
            github.set_milestone_state(milestone["number"], "closed")
    elif not is_closed(ticket) and milestone["state"] == "closed":
        if newer_than(changed, milestone["closed_at"]):
            github.set_milestone_state(milestone["number"], "open")


def run(github, movidesk, config, now):
    since = now - timedelta(hours=config.lookback_hours)
    by_ticket = None
    for ticket in movidesk.updated_since(since):
        if MILESTONE_TAG in (ticket.get("tags") or []):
            if by_ticket is None:
                by_ticket = {
                    find_milestone_ticket(m): m for m in github.milestones()
                }
            milestone = by_ticket.get(ticket["id"])
            if milestone is not None:
                sync_milestone(ticket, milestone, github)
        elif ticket.get("sequence"):
            sync_issue(ticket, github, config)
