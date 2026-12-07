# Changelog

All notable changes to cifi are documented here.

The format follows Keep a Changelog and Semantic Versioning.

## [0.2.2a0] - Unreleased

### Added
- Complete built-in deterministic rule catalogue R001–R015.
- A Python compatibility CI matrix for Python 3.10–3.13.
- Release-gate checks for benchmark category, fingerprint and confidence.
- Wheel packaging of the curated benchmark corpus.

### Changed
- Align package metadata and CLI version at 0.2.2a0.
- Use the Tesslore-scoped distribution name `tesslore-cifi`; retain the `cifi` CLI and import package.
- Update documentation to describe current parser, rule, benchmark and installation scope.
- Make parser and environment detection case-insensitive.
- Make the benchmark command fail when a declared release gate is not met.

### Fixed
- Keep caller-owned custom rule lists unchanged when constructing the rule engine.
- Avoid retaining stale derived classification or confidence when a report is processed repeatedly.
- Report zero confidence for diagnostics that do not match a built-in rule.
- Resolve benchmark fixtures from an installed package as well as a source checkout.

### Security and repository hygiene
- Ignore local credentials, generated coverage data and Python bytecode.
- Remove generated artifacts from the tracked source tree in this release-readiness change.
