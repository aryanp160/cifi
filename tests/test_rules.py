from cifi.models import (
    CIFailureReport,
    ConfidenceLevel,
    DiagnosticItem,
    FailureCategory,
)
from cifi.rules import RuleEngine


def classify(text: str, log_text: str = ""):
    report = CIFailureReport(diagnostics=[DiagnosticItem(summary=text, message=text)])
    return RuleEngine().process_report(report, log_text=log_text).diagnostics[0]


def test_missing_dependency_has_explainability_and_fingerprint():
    diag = classify("ModuleNotFoundError: No module named 'requests'")
    assert diag.category == FailureCategory.MISSING_DEPENDENCY
    assert diag.rule_match.rule_id == "R002"
    assert diag.confidence_level == ConfidenceLevel.HIGH
    assert diag.fingerprint == "GENERIC-MISSING-DEPENDENCY-R002"
    assert diag.explainability is not None
    assert diag.suggested_remediation


def test_memory_exceeded_has_stable_fingerprint():
    diag = classify("FATAL ERROR: JavaScript heap out of memory")
    assert diag.category == FailureCategory.MEMORY_EXCEEDED
    assert diag.fingerprint == "SYS-MEMORY-OOM-001"


def test_all_fifteen_rule_ids_are_registered():
    ids = {rule.rule_id for rule in RuleEngine().rules}
    assert ids == {f"R{number:03d}" for number in range(1, 16)}


def test_type_error_is_not_misclassified_as_compilation_error():
    diag = classify("TypeError: expected string, got integer")
    assert diag.category == FailureCategory.TYPE_MISMATCH
    assert diag.rule_match.rule_id == "R011"


def test_dependency_conflict_is_classified():
    diag = classify("npm ERR! ERESOLVE unable to resolve dependency tree")
    assert diag.category == FailureCategory.DEPENDENCY_CONFLICT
    assert diag.rule_match.rule_id == "R015"


def test_permission_and_file_errors_are_classified():
    permission = classify("PermissionError: [Errno 13] Permission denied")
    missing_file = classify("FileNotFoundError: No such file or directory")
    assert permission.category == FailureCategory.PERMISSION_DENIED
    assert missing_file.category == FailureCategory.FILE_NOT_FOUND


def test_network_database_and_disk_errors_are_classified():
    network = classify("requests.exceptions.ConnectionError: ECONNREFUSED")
    database = classify("relation users does not exist")
    disk = classify("OSError: [Errno 28] No space left on device")
    assert network.category == FailureCategory.NETWORK_ERROR
    assert database.category == FailureCategory.DATABASE_MIGRATION
    assert disk.category == FailureCategory.DISK_SPACE


def test_docker_and_lock_errors_are_classified():
    docker = classify("Error response from daemon: Cannot connect to the Docker daemon")
    lock = classify("database is locked: lock wait timeout")
    assert docker.category == FailureCategory.DOCKER_ERROR
    assert lock.category == FailureCategory.LOCK_TIMEOUT


def test_jest_failed_suite_marker_gets_specific_fingerprint():
    diag = DiagnosticItem(
        summary="Header Component renders user avatar",
        message="FAIL src/components/Header.test.js",
    )
    report = CIFailureReport(diagnostics=[diag])
    processed = RuleEngine().process_report(
        report,
        log_text="FAIL src/components/Header.test.js\\nnpm ERR! Test failed",
    )
    result = processed.diagnostics[0]
    assert result.rule_match is not None
    assert result.rule_match.rule_id == "R003"
    assert result.fingerprint == "JEST-ASSERTION-001"


def test_unmatched_diagnostic_has_low_confidence():
    diag = DiagnosticItem(
        summary="Routine process output",
        message="No supported failure signature is present.",
    )
    processed = RuleEngine().process_report(CIFailureReport(diagnostics=[diag]))
    result = processed.diagnostics[0]
    assert result.category == FailureCategory.UNKNOWN_FAILURE
    assert result.rule_match is None
    assert result.confidence_score == 0.0
    assert result.confidence_level == ConfidenceLevel.LOW


def test_reprocessing_clears_confidence_from_a_previous_match():
    diag = DiagnosticItem(
        summary="ModuleNotFoundError: No module named 'requests'",
        message="ModuleNotFoundError: No module named 'requests'",
    )
    report = CIFailureReport(diagnostics=[diag])
    engine = RuleEngine()

    engine.process_report(report)
    assert diag.rule_match is not None
    assert diag.confidence_score >= 0.85

    diag.summary = "Routine process output"
    diag.message = "No supported failure signature is present."
    engine.process_report(report)

    assert diag.rule_match is None
    assert diag.category == FailureCategory.UNKNOWN_FAILURE
    assert diag.confidence_score == 0.0
    assert diag.confidence_level == ConfidenceLevel.LOW
