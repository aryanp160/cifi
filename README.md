# cifi — deterministic CI failure intelligence

[![CI](https://github.com/aryanp160/cifi/actions/workflows/ci.yml/badge.svg)](https://github.com/aryanp160/cifi/actions/workflows/ci.yml) [![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

cifi is an open-source command-line tool that parses CI logs, extracts diagnostic signals and applies explicit rules to classify a set of common build and test failures. It is designed to be deterministic and inspectable: the same input and rule set produce the same classifications.

- Python: 3.10+
- License: Apache-2.0
- Current development version: 0.2.2a1 (next hardening prerelease candidate; not yet published)
- Current public PyPI distribution: tesslore-cifi==0.2.2a0 (prerelease); 0.2.2a1 contains the hardening changes and is not yet published
- Runtime dependencies: Pydantic, Click and Rich
- No external AI service is required for parsing, classification or remediation guidance

## What it does

cifi currently includes format-aware parsing for GitHub Actions annotations, pytest, Jest, Cargo and a generic fallback. Its rule engine contains 15 built-in signature rules (R001–R015) for selected failure categories. A diagnostic can include a category, matched rule, deterministic fingerprint, confidence level, explanation, source location and suggested next step.

A rule match is a heuristic classification, not proof of root cause. Confidence is a categorical indicator derived from the rule's configured score; it is not a calibrated probability. Logs that do not match a supported signature may remain unclassified.

## Install

The currently published PyPI version is a prerelease, so explicitly allow prereleases and pin the version:

    python -m pip install --pre "tesslore-cifi==0.2.2a0"
    cifi --version

For a source checkout or local development:

    git clone https://github.com/aryanp160/cifi.git
    cd cifi
    python -m pip install -e ".[dev]"
    python -m pytest

The installed command is cifi, and the Python import package is cifi.

## Quick start

Parse a log file:

    cifi parse build.log

Export machine-readable JSON:

    cifi parse build.log --json

Write the report to a file:

    cifi parse build.log --json --output report.json

Send log text over stdin:

    cat build.log | cifi parse --json

Force a parser when automatic detection is not appropriate:

    cifi parse build.log --parser pytest --verbose

List available rules and run the curated regression corpus:

    cifi rules
    cifi benchmark

The --ai-prompt option formats the report for optional downstream use by an LLM. It does not call a model or transmit logs.

## GitHub Actions integration

The separate [cifi-actions repository](https://github.com/aryanp160/cifi-actions) provides a composite GitHub Action for diagnosing a saved CI log, writing a JSON report and adding a diagnostic summary to the workflow run.

The action currently uses the published tesslore-cifi prerelease. Its README documents the required log-capture pattern, parser selection, outputs, path restrictions and failure behavior.

## Built-in rule catalogue

| ID | Failure category | Typical signatures |
|---|---|---|
| R001 | Compilation or syntax error | SyntaxError, compiler error codes |
| R002 | Missing dependency | ModuleNotFoundError, Cannot find module |
| R003 | Assertion failure | AssertionError, failed expectations |
| R004 | Timeout | timed out, TimeoutError |
| R005 | Permission denied | EACCES, PermissionError, authorization failures |
| R006 | File not found | FileNotFoundError, ENOENT |
| R007 | Memory exceeded | OOMKilled, MemoryError, heap exhaustion |
| R008 | Network failure | ECONNREFUSED, DNS resolution failures |
| R009 | Database migration | missing tables/relations, migration failures |
| R010 | Missing environment variable | missing required environment keys |
| R011 | Type mismatch | TypeError, incompatible types |
| R012 | Lock timeout | deadlock and lock acquisition failures |
| R013 | Docker failure | daemon, image pull and build failures |
| R014 | Disk space | ENOSPC, no space left on device |
| R015 | Dependency conflict | ERESOLVE, ResolutionImpossible |

Rules use regular-expression signatures over parser diagnostics. They are intentionally conservative and are not a replacement for reviewing the surrounding log, application context or infrastructure.

## Benchmarking and limitations

The repository contains a small, curated benchmark corpus described by benchmarks/manifest.json. The benchmark command checks each case's expected category, fingerprint and confidence label, then enforces the accuracy, runtime and regression limits declared in that manifest.

The corpus currently contains seventeen synthetic cases covering all 15 rule IDs, with separate GitHub Actions, pytest, Jest and uv examples. These fixtures are a regression set, not a representative sample of all real-world CI failures. Its results measure only those fixtures; they must not be interpreted as general accuracy across all CI systems, repositories or failure modes. Runtime is machine- and environment-dependent.

Supported log formats and signatures are evolving. cifi does not currently claim complete CI-provider coverage, automatic root-cause proof or universal diagnosis coverage.

## Architecture

    log input
      -> format selection
      -> parser
      -> diagnostic normalisation
      -> deterministic rule engine
      -> fingerprint and explainability metadata
      -> Rich terminal / JSON / optional LLM prompt text

## Contributing

Issues and pull requests are welcome. Please read CONTRIBUTING.md before opening a pull request. For security-sensitive reports, follow SECURITY.md. Never include production logs, credentials, tokens or personal data.

## License

Apache-2.0. See LICENSE.
