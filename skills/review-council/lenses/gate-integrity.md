# Lens: gate-integrity

Find places where the change made a check easier to pass instead of making the code right.

Hunt, in the diff:
- Tests removed, skipped, marked flaky, or narrowed.
- Assertions loosened: exact → approximate, value → "truthy", expected value updated to match
  new output without the design saying so.
- Thresholds, timeouts, retries or coverage limits relaxed.
- Errors swallowed, catch-alls added, failures turned into logs.
- Lint, type or check suppressions added (`ignore`, `any`, `nolint`, `@ts-expect-error`).
- Checks or CI config changed, including boundary or architecture rules (dependency-cruiser,
  eslint boundaries, import rules) and new suppressions of them.
- New import edges against the allowed direction, or files changed outside the slice's Owns list
  in `design.html`.

For each, answer one question: does this relaxation silence the failure the check was there
for? If yes, it's a finding. If the design asked for it, say which passage.

## Missed before
