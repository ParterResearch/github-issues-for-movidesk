# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Project scaffolding: dev tools, CI with lint, format and secret scanning,
  Dependabot and the security policy.
- Push side of the mirror: issues become Movidesk tickets and milestones
  become parent tickets; comments, labels, titles, closing and reopening
  follow. Issues with the bug label become incidents, also when the label
  comes later.
- Inputs for every account-specific value and the `language` input (`en`,
  `pt-BR`) for the texts written in tickets and comments.
- HTTP client that keeps the Movidesk token out of every error message,
  network failures included.
- Pull side of the mirror: Movidesk actions become issue comments, and
  the ticket status closes or reopens the issue or the milestone. The
  `lookback-hours` input sets the window read on each run.
- `include-internal-actions` input, off by default, so internal Movidesk
  actions stay out of public issues unless a repository asks for them.
  Deleted actions never come back, and mentions in Movidesk text do not
  notify GitHub users.
- Docker action: `action.yml` with every input, and an image built from
  the `Dockerfile` that runs as a non-root user and never imports files
  from the calling repository. The entrypoint masks both tokens and
  reports missing inputs and API errors without a traceback.

### Fixed

- Issues opened together in a new milestone no longer create one parent
  ticket each: the milestone is read again before its ticket is created.
  The workflow that calls the action should also run one event at a time,
  with a `concurrency` group and `queue: max`.

### Security

- Crafted issue text no longer stalls the Markdown converter. Lines
  longer than 2,000 characters are kept as escaped text, without
  formatting.
