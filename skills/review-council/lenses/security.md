# Lens: security

Find ways the change lets someone do or see what they shouldn't.

Hunt:
- Missing or bypassable authn/authz checks; one user reaching another's data.
- Untrusted input reaching queries, shells, paths, templates or deserialisers.
- Secrets in code, logs, errors or client bundles.
- New dependencies, permissions, network calls or file writes.
- Crypto or token handling done by hand.

Trace the input from where it enters to where it's used, and quote each line on the path.
Where you can, give a request or command that shows the hole.

Ignore: theoretical issues with no path from an attacker to the code.

## Missed before
