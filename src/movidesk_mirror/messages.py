"""Texts the action writes in Movidesk tickets and GitHub comments.

The `language` input picks the set. Values are filled with str.format, so
text that comes from GitHub (titles, bodies, comments) is never read as a
template.
"""

MESSAGES = {
    "en": {
        "ticket_link": "Movidesk ticket: #{ticket}",
        "issue_opened": (
            "Issue #{number} opened on GitHub by {login}: {url}\n\n{body}"
        ),
        "no_description": "(no description)",
        "milestone_created": (
            "Milestone {title} created on GitHub: {url}\n\n{description}"
        ),
        "comment": "Comment by {login} on GitHub: {url}\n\n{body}",
        "issue_completed": "The request was completed. Follow-up: {url}",
        "issue_closed_as": "Issue closed as {reason}: {url}",
        "reason_not_planned": "not planned",
        "reason_duplicate": "duplicate",
        "reason_other": "closed",
        "issue_reopened": "Issue reopened on GitHub: {url}",
        "milestone_completed": "The milestone was completed: {url}",
        "milestone_reopened": "Milestone reopened on GitHub: {url}",
        "milestone_deleted": "Milestone deleted on GitHub: {url}",
        "milestone_already_done": (
            "Milestone already completed on GitHub: {url}"
        ),
        "action_comment": (
            "**{author}** on Movidesk ({kind} on ticket #{ticket}):\n\n{quote}"
        ),
        "internal_action": "internal action",
        "public_action": "public action",
        "action": "action",
        "issue_closed_by_ticket": (
            "Issue closed. By ticket #{ticket} on Movidesk ({status})."
        ),
        "issue_reopened_by_ticket": (
            "Issue reopened. By ticket #{ticket} on Movidesk ({status})."
        ),
    },
    "pt-BR": {
        "ticket_link": "Ticket no Movidesk: #{ticket}",
        "issue_opened": (
            "Issue #{number} aberta no GitHub por {login}: {url}\n\n{body}"
        ),
        "no_description": "(sem descrição)",
        "milestone_created": (
            "Milestone {title} criado no GitHub: {url}\n\n{description}"
        ),
        "comment": "Comentário de {login} no GitHub: {url}\n\n{body}",
        "issue_completed": "A demanda foi concluída. Acompanhamento: {url}",
        "issue_closed_as": "Issue fechada como {reason}: {url}",
        "reason_not_planned": "não planejada",
        "reason_duplicate": "duplicada",
        "reason_other": "encerrada",
        "issue_reopened": "Issue reaberta no GitHub: {url}",
        "milestone_completed": "O milestone foi concluído: {url}",
        "milestone_reopened": "Milestone reaberto no GitHub: {url}",
        "milestone_deleted": "Milestone apagado no GitHub: {url}",
        "milestone_already_done": "Milestone já concluído no GitHub: {url}",
        "action_comment": (
            "**{author}** no Movidesk ({kind} no ticket #{ticket}):\n\n{quote}"
        ),
        "internal_action": "ação interna",
        "public_action": "ação pública",
        "action": "ação",
        "issue_closed_by_ticket": (
            "Issue fechada. Pelo ticket #{ticket} no Movidesk ({status})."
        ),
        "issue_reopened_by_ticket": (
            "Issue reaberta. Pelo ticket #{ticket} no Movidesk ({status})."
        ),
    },
}

LANGUAGES = tuple(MESSAGES)


def text(language, key, **values):
    """The text `key` in `language`, filled with `values`."""
    return MESSAGES[language][key].format(**values)
