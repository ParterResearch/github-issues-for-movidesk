"""Action inputs, read from the environment and checked once.

GitHub passes each input of a Docker action as the variable
`INPUT_<NAME>`, upper case and with the hyphens kept (`INPUT_PERSON-ID`).
The tokens stay out of the config objects, so they never show up in a
repr or a log line.
"""

from dataclasses import dataclass

from movidesk_mirror.messages import LANGUAGES

# Status names of a Movidesk account created with the default settings.
DEFAULT_STATUS_NEW = "Novo"
DEFAULT_STATUS_RESOLVED = "Resolvido"
DEFAULT_STATUS_CLOSED = "Fechado"


class ConfigError(ValueError):
    """A missing or invalid input, with a message for the workflow log."""


@dataclass(frozen=True)
class PushConfig:
    """Who opens the tickets, where they go and how they are written."""

    person_id: str
    team: str
    service_id: int
    category: str
    urgency: str
    bug_label: str
    bug_service_id: int
    bug_category: str
    bug_urgency: str
    status_new: str
    status_resolved: str
    status_closed: str
    subject_prefix: str
    language: str


@dataclass(frozen=True)
class PullConfig:
    """How far back to read the tickets and which actions to bring."""

    lookback_hours: int
    include_internal_actions: bool
    language: str


def read(env, name, default=""):
    """The input `name`, without surrounding spaces, or `default`."""
    return env.get(f"INPUT_{name.upper()}", "").strip() or default


def required(env, *names):
    missing = [name for name in names if not read(env, name)]
    if missing:
        raise ConfigError(f"Missing required input: {', '.join(missing)}.")


def number(env, name, default=None):
    value = read(env, name)
    if not value:
        return default
    if not value.isdigit():
        raise ConfigError(f"Input {name} must be a number, got {value!r}.")
    return int(value)


def flag(env, name, default=False):
    value = read(env, name).lower()
    if not value:
        return default
    if value not in ("true", "false"):
        raise ConfigError(
            f"Input {name} must be true or false, got {value!r}."
        )
    return value == "true"


def language(env):
    value = read(env, "language", "en")
    if value not in LANGUAGES:
        options = ", ".join(LANGUAGES)
        raise ConfigError(f"Input language must be one of: {options}.")
    return value


MODES = ("push", "pull")


def mode(env):
    required(env, "mode")
    value = read(env, "mode")
    if value not in MODES:
        raise ConfigError(f"Input mode must be push or pull, got {value!r}.")
    return value


def tokens(env):
    """(GitHub token, Movidesk token); both are required."""
    required(env, "github-token", "movidesk-token")
    return read(env, "github-token"), read(env, "movidesk-token")


def push_config(env):
    required(env, "person-id", "team", "service-id")
    service_id = number(env, "service-id")
    category = read(env, "category")
    urgency = read(env, "urgency")
    repository = env.get("GITHUB_REPOSITORY", "")
    return PushConfig(
        person_id=read(env, "person-id"),
        team=read(env, "team"),
        service_id=service_id,
        category=category,
        urgency=urgency,
        bug_label=read(env, "bug-label", "bug"),
        bug_service_id=number(env, "bug-service-id", service_id),
        bug_category=read(env, "bug-category", category),
        bug_urgency=read(env, "bug-urgency", urgency),
        status_new=read(env, "status-new", DEFAULT_STATUS_NEW),
        status_resolved=read(env, "status-resolved", DEFAULT_STATUS_RESOLVED),
        status_closed=read(env, "status-closed", DEFAULT_STATUS_CLOSED),
        subject_prefix=read(
            env, "subject-prefix", repository.rsplit("/", 1)[-1]
        ),
        language=language(env),
    )


def pull_config(env):
    lookback_hours = number(env, "lookback-hours", 48)
    if lookback_hours < 1:
        raise ConfigError("Input lookback-hours must be at least 1.")
    return PullConfig(
        lookback_hours=lookback_hours,
        include_internal_actions=flag(env, "include-internal-actions"),
        language=language(env),
    )
