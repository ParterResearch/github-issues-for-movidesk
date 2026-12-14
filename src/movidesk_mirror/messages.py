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
    },
}

LANGUAGES = tuple(MESSAGES)


def text(language, key, **values):
    """The text `key` in `language`, filled with `values`."""
    return MESSAGES[language][key].format(**values)
