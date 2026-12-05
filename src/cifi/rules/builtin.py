import re
from typing import Optional

from cifi.models import (
    DiagnosticItem,
    ExplainabilityBlock,
    FailureCategory,
    RuleMatchMetadata,
    RulePriority,
)
from cifi.rules.base import Rule


class RegexRule(Rule):
    """Shared implementation for conservative, explainable signature rules."""

    pattern: re.Pattern[str]
    remediation: str
    confidence: float = 0.90

    def evaluate(self, diag: DiagnosticItem) -> Optional[RuleMatchMetadata]:
        text = f"{diag.summary}\n{diag.message}"
        match = self.pattern.search(text)
        if match is None:
            return None

        matched = match.group(0).strip()
        diag.suggested_remediation = self.remediation
        diag.confidence_score = self.confidence
        diag.explainability = ExplainabilityBlock(
            rule_id=self.rule_id,
            matched_expression=matched,
            stack_keyword=matched,
            reason=self.description,
        )
        return RuleMatchMetadata(
            rule_id=self.rule_id,
            rule_name=self.name,
            description=self.description,
            confidence=self.confidence,
            priority=self.priority,
        )


class CompilationErrorRule(RegexRule):
    rule_id = "R001"
    name = "Compilation or Syntax Error"
    description = "The compiler or language parser reported a source syntax or compilation error."
    category = FailureCategory.COMPILATION_ERROR
    priority = RulePriority.CRITICAL
    confidence = 0.96
    remediation = "Inspect the compiler diagnostic and reported source location; correct the syntax or compilation issue."
    pattern = re.compile(
        r"(SyntaxError|IndentationError|compilation failed|compile error|error\[E\d+\])",
        re.IGNORECASE,
    )


class MissingDependencyRule(RegexRule):
    rule_id = "R002"
    name = "Missing Dependency"
    description = "A required package, module, or dependency could not be resolved."
    category = FailureCategory.MISSING_DEPENDENCY
    priority = RulePriority.HIGH
    confidence = 0.98
    remediation = "Check the import name, dependency declaration, lockfile and CI installation step."
    pattern = re.compile(
        r"(ModuleNotFoundError|No module named|Cannot find module|package not found|Could not resolve dependency|ImportError)",
        re.IGNORECASE,
    )


class AssertionFailureRule(RegexRule):
    rule_id = "R003"
    name = "Test Assertion Failure"
    description = "A test framework reported a failed assertion or expectation."
    category = FailureCategory.ASSERTION_FAILURE
    priority = RulePriority.HIGH
    confidence = 0.95
    remediation = "Compare the expected and actual values, then inspect the failing test and code path."
    pattern = re.compile(
        r"(AssertionError|assert |Expected:|Jest Test Failure|Pytest Failure|Test failed|^FAIL\\s+)",
        re.IGNORECASE,
    )


class TimeoutRule(RegexRule):
    rule_id = "R004"
    name = "Execution Timeout"
    description = "A process, job, request or test exceeded its configured time limit."
    category = FailureCategory.TIMEOUT
    priority = RulePriority.MEDIUM
    confidence = 0.90
    remediation = "Determine whether the timeout is caused by a slow operation, blocked resource or an undersized time limit."
    pattern = re.compile(
        r"(timed out|TimeoutError|Job cancelled after|exceeded maximum time)",
        re.IGNORECASE,
    )


class PermissionDeniedRule(RegexRule):
    rule_id = "R005"
    name = "Permission or Authentication Denied"
    description = "The operation was rejected because required permissions or credentials were missing or insufficient."
    category = FailureCategory.PERMISSION_DENIED
    priority = RulePriority.HIGH
    confidence = 0.92
    remediation = "Verify the executing identity, file or resource permissions, token validity and CI secret access."
    pattern = re.compile(
        r"(PermissionError|EACCES|permission denied|401 Unauthorized|403 Forbidden|authentication failed)",
        re.IGNORECASE,
    )


class FileNotFoundRule(RegexRule):
    rule_id = "R006"
    name = "File Not Found"
    description = "A required file or path could not be found during the build or test."
    category = FailureCategory.FILE_NOT_FOUND
    priority = RulePriority.HIGH
    confidence = 0.94
    remediation = "Verify the path, working directory, case sensitivity and preceding artifact-generation steps."
    pattern = re.compile(
        r"(FileNotFoundError|No such file or directory|ENOENT|cannot find the path specified)",
        re.IGNORECASE,
    )


class MemoryExceededRule(RegexRule):
    rule_id = "R007"
    name = "Memory Exceeded / Out of Memory"
    description = "A process or container appears to have exceeded its available memory."
    category = FailureCategory.MEMORY_EXCEEDED
    priority = RulePriority.CRITICAL
    confidence = 0.98
    remediation = "Inspect memory limits and peak usage; reduce memory pressure or adjust the runner/container allocation."
    pattern = re.compile(
        r"(Out of memory|MemoryError|OOMKilled|JavaScript heap out of memory|malloc failed|std::bad_alloc)",
        re.IGNORECASE,
    )


class NetworkConnectionRule(RegexRule):
    rule_id = "R008"
    name = "Network Connection Failure"
    description = "A network connection, DNS lookup or remote endpoint operation failed."
    category = FailureCategory.NETWORK_ERROR
    priority = RulePriority.HIGH
    confidence = 0.93
    remediation = "Check DNS, endpoint availability, proxy configuration, network policy and retry behaviour."
    pattern = re.compile(
        r"(ECONNREFUSED|Connection refused|ENOTFOUND|EAI_AGAIN|Temporary failure in name resolution|Name or service not known|socket\.gaierror)",
        re.IGNORECASE,
    )


class DatabaseMigrationRule(RegexRule):
    rule_id = "R009"
    name = "Database Schema or Migration Issue"
    description = "The application or migration process reported a missing or incompatible database schema."
    category = FailureCategory.DATABASE_MIGRATION
    priority = RulePriority.HIGH
    confidence = 0.91
    remediation = "Check migration history, database connectivity, schema state and migration ordering before retrying."
    pattern = re.compile(
        r"(no such table|relation .* does not exist|table .* doesn't exist|migration .* failed|schema .* missing|alembic.*upgrade)",
        re.IGNORECASE,
    )


class EnvironmentVariableRule(RegexRule):
    rule_id = "R010"
    name = "Missing Environment Variable"
    description = "A required environment variable or secret appears to be missing."
    category = FailureCategory.ENVIRONMENT_VARIABLE
    priority = RulePriority.HIGH
    confidence = 0.94
    remediation = "Verify the variable name and configure the required value in the CI environment or secret store."
    pattern = re.compile(
        r"(KeyError:\s*['\"][A-Z0-9_]+['\"]|missing required environment variable|Environment variable \w+ is not set)",
        re.IGNORECASE,
    )


class TypeMismatchRule(RegexRule):
    rule_id = "R011"
    name = "Type Mismatch"
    description = "A runtime or static type check reported incompatible values or types."
    category = FailureCategory.TYPE_MISMATCH
    priority = RulePriority.MEDIUM
    confidence = 0.91
    remediation = "Inspect the reported values and function or API contract; correct the type or conversion at the boundary."
    pattern = re.compile(
        r"(TypeError|incompatible types|type mismatch|cannot assign .* to|expected .* got)",
        re.IGNORECASE,
    )


class LockTimeoutRule(RegexRule):
    rule_id = "R012"
    name = "Lock or Resource Deadlock"
    description = "A process could not acquire a required lock or reported a deadlock."
    category = FailureCategory.LOCK_TIMEOUT
    priority = RulePriority.HIGH
    confidence = 0.91
    remediation = "Inspect lock ownership, transaction boundaries, concurrent jobs and resource-release paths."
    pattern = re.compile(
        r"(deadlock detected|lock wait timeout|could not obtain lock|database is locked|resource deadlock|timeout acquiring lock)",
        re.IGNORECASE,
    )


class DockerContainerRule(RegexRule):
    rule_id = "R013"
    name = "Docker Container Failure"
    description = "The Docker daemon or image build/pull process reported an operational failure."
    category = FailureCategory.DOCKER_ERROR
    priority = RulePriority.HIGH
    confidence = 0.92
    remediation = "Inspect the Docker daemon, image reference, registry credentials, build context and Dockerfile step."
    pattern = re.compile(
        r"(Cannot connect to the Docker daemon|Error response from daemon|ImagePullBackOff|failed to solve|failed to pull image|docker build failed)",
        re.IGNORECASE,
    )


class DiskSpaceRule(RegexRule):
    rule_id = "R014"
    name = "Disk Space Exhausted"
    description = "The filesystem or storage quota appears to be exhausted."
    category = FailureCategory.DISK_SPACE
    priority = RulePriority.HIGH
    confidence = 0.97
    remediation = "Inspect runner disk usage and quotas; remove safe temporary artifacts or increase available storage."
    pattern = re.compile(
        r"(No space left on device|ENOSPC|disk quota exceeded|not enough space on disk)",
        re.IGNORECASE,
    )


class DependencyConflictRule(RegexRule):
    rule_id = "R015"
    name = "Dependency Version Conflict"
    description = "The dependency resolver reported incompatible or unsatisfiable package constraints."
    category = FailureCategory.DEPENDENCY_CONFLICT
    priority = RulePriority.HIGH
    confidence = 0.94
    remediation = "Inspect declared constraints and the lockfile, then resolve incompatible package versions."
    pattern = re.compile(
        r"(ResolutionImpossible|ERESOLVE|Conflicting dependencies|peer dep.*conflict|version conflict|unsatisfiable.*dependencies)",
        re.IGNORECASE,
    )
