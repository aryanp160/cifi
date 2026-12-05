# Contributing to cifi

Thanks for helping improve cifi. The project favours small, reviewable changes, deterministic behaviour and diagnostics that retain enough context for a human to verify the result.

## Development setup

Use Python 3.10 or newer.

```bash
python -m venv .venv
# Activate the environment, then:
python -m pip install -e ".[dev]"
python -m pytest
cifi benchmark
```

## Adding or changing a rule

1. Add or update a deterministic rule in `src/cifi/rules/builtin.py`.
2. Register it in `src/cifi/rules/engine.py` and export it from `src/cifi/rules/__init__.py`.
3. Add unit tests for the expected match, a nearby non-match and the category/fingerprint/confidence behaviour.
4. Add a synthetic, non-sensitive fixture and expected result to `benchmarks/manifest.json`.
5. Run the full test suite and `cifi benchmark`.

Rule confidence scores are heuristic indicators, not calibrated probabilities. A rule should not claim a root cause that its signature cannot establish. Unmatched diagnostics should remain low confidence.

## Log fixtures and privacy

Use synthetic logs or carefully redacted examples. Never commit production build logs, API tokens, passwords, private keys, session cookies, personal information, customer identifiers or proprietary source code. Keep fixtures minimal and document the signal they are intended to exercise.

## Pull requests

- Explain the problem and the reason for the change.
- Include tests and update documentation where behaviour changes.
- Avoid adding runtime dependencies unless there is a clear need.
- Keep parser output, JSON fields and CLI behaviour backwards compatible where practical; describe breaking changes explicitly.
- Do not claim broad accuracy from the curated regression corpus. It is a smoke/regression set, not a representative sample of real-world failures.

Pull requests run the GitHub Actions matrix for Python 3.10–3.13, the curated benchmark gate and a wheel-install smoke test.
