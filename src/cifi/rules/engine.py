from typing import List, Optional

from cifi.intelligence.detectors import EnvironmentDetector
from cifi.intelligence.fingerprints import FingerprintGenerator
from cifi.models import CIFailureReport, FailureCategory
from cifi.rules.base import Rule
from cifi.rules.builtin import (
    AssertionFailureRule,
    CompilationErrorRule,
    DatabaseMigrationRule,
    DependencyConflictRule,
    DockerContainerRule,
    DiskSpaceRule,
    EnvironmentVariableRule,
    FileNotFoundRule,
    LockTimeoutRule,
    MemoryExceededRule,
    MissingDependencyRule,
    NetworkConnectionRule,
    PermissionDeniedRule,
    TimeoutRule,
    TypeMismatchRule,
)


class RuleEngine:
    """Evaluate deterministic rules and attach fingerprints and explainability."""

    def __init__(self, rules: Optional[List[Rule]] = None):
        configured_rules = rules if rules is not None else [
            CompilationErrorRule(),
            MissingDependencyRule(),
            AssertionFailureRule(),
            TimeoutRule(),
            PermissionDeniedRule(),
            FileNotFoundRule(),
            MemoryExceededRule(),
            NetworkConnectionRule(),
            DatabaseMigrationRule(),
            EnvironmentVariableRule(),
            TypeMismatchRule(),
            LockTimeoutRule(),
            DockerContainerRule(),
            DiskSpaceRule(),
            DependencyConflictRule(),
        ]
        # Copy before sorting: do not mutate a caller-owned list.
        self.rules = sorted(
            configured_rules,
            key=lambda rule: getattr(rule, "priority", 50),
            reverse=True,
        )

    def process_report(self, report: CIFailureReport, log_text: str = "") -> CIFailureReport:
        """Classify diagnostics using the first matching priority-ordered rule."""
        if log_text:
            language, framework = EnvironmentDetector.detect(log_text)
            report.detected_language = language
            report.detected_framework = framework

        for diagnostic in report.diagnostics:
            # Only clear the category when it was previously assigned by this engine.
            if diagnostic.rule_match is not None:
                diagnostic.category = FailureCategory.UNKNOWN_FAILURE
            diagnostic.rule_match = None
            diagnostic.fingerprint = None
            diagnostic.explainability = None
            diagnostic.suggested_remediation = None
            diagnostic.confidence_score = 0.0

            for rule in self.rules:
                match = rule.evaluate(diagnostic)
                if match is None:
                    continue

                diagnostic.rule_match = match
                diagnostic.category = rule.category
                diagnostic.fingerprint = FingerprintGenerator.generate(
                    diagnostic,
                    report.detected_language,
                    report.detected_framework,
                )
                break

        return report
