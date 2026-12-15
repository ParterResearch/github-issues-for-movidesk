"""Entrypoint of the Docker action: `python -m movidesk_mirror`.

The tokens are masked before anything else is printed, so the runner
hides them from the log even if a later message carried one.
"""

import json
import os
import sys
from datetime import UTC, datetime

from movidesk_mirror import pull, push
from movidesk_mirror.api import ApiError
from movidesk_mirror.clients import build_clients
from movidesk_mirror.config import (
    ConfigError,
    mode,
    pull_config,
    push_config,
    read,
    tokens,
)


def mask_tokens(env):
    for name in ("github-token", "movidesk-token"):
        value = read(env, name)
        if value:
            print(f"::add-mask::{value}")


def main(env, now=None):
    """Run one mirror pass; returns the exit code."""
    mask_tokens(env)
    try:
        selected = mode(env)
        github_token, movidesk_token = tokens(env)
        config = push_config(env) if selected == "push" else pull_config(env)
        github, movidesk = build_clients(
            github_token, movidesk_token, env["GITHUB_REPOSITORY"]
        )
        if selected == "push":
            with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as file:
                event = json.load(file)
            push.handle(
                env["GITHUB_EVENT_NAME"], event, github, movidesk, config
            )
        else:
            pull.run(github, movidesk, config, now or datetime.now(UTC))
    except (ConfigError, ApiError) as error:
        print(f"::error::{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(os.environ))
