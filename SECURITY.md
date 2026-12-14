# Security policy

## Reporting a vulnerability

Report vulnerabilities privately through
[GitHub private vulnerability reporting](https://github.com/ParterResearch/github-issues-for-movidesk/security/advisories/new).
Do not open a public issue for them.

Include the affected version, how to reproduce it and the impact you
expect. Never include a real Movidesk or GitHub token in the report.

## Supported versions

Only the latest release receives fixes.

## Handling tokens

The action reads the Movidesk and GitHub tokens from its inputs, which
must come from repository or organization secrets. The Movidesk API takes
the token in the query string, so the action never logs a request URL and
its error messages leave the query out.
