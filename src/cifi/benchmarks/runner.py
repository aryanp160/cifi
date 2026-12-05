import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from cifi.pipeline import LogIntelligencePipeline


class BenchmarkCaseResult(BaseModel):
    case_id: str
    category_folder: str
    filename: str
    passed: bool
    actual_category: str = "unknown"
    actual_fingerprint: str = "UNKNOWN-000"
    actual_confidence: str = "LOW"
    execution_time_ms: float = 0.0
    error_message: Optional[str] = None


class BenchmarkReport(BaseModel):
    version: str = "0.2.2a0"
    total_cases: int = 0
    passed_cases: int = 0
    accuracy_rate: float = 0.0
    avg_runtime_ms: float = 0.0
    regression_count: int = 0
    sla_passed: bool = False
    sla_violations: List[str] = Field(default_factory=list)
    results: List[BenchmarkCaseResult] = Field(default_factory=list)
    category_summaries: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


class BenchmarkRunner:
    """Run the versioned benchmark corpus and enforce its declared SLA targets."""

    def __init__(self, benchmarks_dir: Optional[str] = None):
        if benchmarks_dir is not None:
            self.benchmarks_dir = Path(benchmarks_dir).resolve()
        else:
            packaged_corpus = Path(__file__).resolve().parent / "corpus"
            repository_corpus = Path(__file__).resolve().parents[3] / "benchmarks"
            self.benchmarks_dir = (
                packaged_corpus if (packaged_corpus / "manifest.json").is_file()
                else repository_corpus
            )

        self.manifest_path = self.benchmarks_dir / "manifest.json"

    def run(self) -> BenchmarkReport:
        """Evaluate every manifest case and compare results to manifest expectations."""
        if not self.manifest_path.is_file():
            raise FileNotFoundError(
                f"Benchmark manifest not found at {self.manifest_path}"
            )

        with self.manifest_path.open("r", encoding="utf-8") as handle:
            manifest = json.load(handle)

        cases = manifest.get("cases", [])
        targets = manifest.get("sla_targets", {})
        if not isinstance(cases, list):
            raise ValueError("Benchmark manifest 'cases' must be a list.")

        pipeline = LogIntelligencePipeline()
        results: List[BenchmarkCaseResult] = []
        category_stats: Dict[str, Dict[str, Any]] = {}
        total_runtime_ms = 0.0
        executed_cases = 0
        passed_cases = 0

        for case in cases:
            case_id = str(case.get("id", "unnamed"))
            category_folder = str(case.get("category_folder", ""))
            filename = str(case.get("filename", ""))
            relative_path = Path(category_folder) / filename
            log_path = (self.benchmarks_dir / relative_path).resolve()

            # The manifest is trusted project data, but keep paths inside the corpus.
            if not log_path.is_relative_to(self.benchmarks_dir):
                raise ValueError(f"Benchmark case escapes corpus directory: {relative_path}")

            expected_category = str(case["expected_category"])
            expected_fingerprint = str(case["expected_fingerprint"])
            expected_confidence = str(case.get("expected_confidence", "HIGH")).upper()

            if not log_path.is_file():
                results.append(
                    BenchmarkCaseResult(
                        case_id=case_id,
                        category_folder=category_folder,
                        filename=filename,
                        passed=False,
                        error_message=f"Benchmark log file missing: {relative_path}",
                    )
                )
                continue

            content = log_path.read_text(encoding="utf-8", errors="replace")
            report = pipeline.run(content, source_name=filename)
            executed_cases += 1
            runtime_ms = report.execution_time_ms or 0.0
            total_runtime_ms += runtime_ms

            diagnostic = report.diagnostics[0] if report.diagnostics else None
            actual_category = diagnostic.category.value if diagnostic else "unknown"
            actual_fingerprint = (
                diagnostic.fingerprint or "GENERIC-001" if diagnostic else "UNKNOWN-000"
            )
            actual_confidence = (
                diagnostic.confidence_level.value if diagnostic else "LOW"
            )

            checks = {
                "category": actual_category == expected_category,
                "fingerprint": actual_fingerprint == expected_fingerprint,
                "confidence": actual_confidence == expected_confidence,
            }
            passed = all(checks.values())
            if passed:
                passed_cases += 1

            category_stats.setdefault(
                category_folder,
                {"total": 0, "passed": 0, "time_ms": 0.0},
            )
            category_stats[category_folder]["total"] += 1
            category_stats[category_folder]["time_ms"] += runtime_ms
            if passed:
                category_stats[category_folder]["passed"] += 1

            failures = [
                name for name, succeeded in checks.items() if not succeeded
            ]
            error_message = None
            if failures:
                error_message = (
                    f"Failed {', '.join(failures)} check(s): expected "
                    f"{expected_category}/{expected_fingerprint}/{expected_confidence}, "
                    f"got {actual_category}/{actual_fingerprint}/{actual_confidence}"
                )

            results.append(
                BenchmarkCaseResult(
                    case_id=case_id,
                    category_folder=category_folder,
                    filename=filename,
                    passed=passed,
                    actual_category=actual_category,
                    actual_fingerprint=actual_fingerprint,
                    actual_confidence=actual_confidence,
                    execution_time_ms=runtime_ms,
                    error_message=error_message,
                )
            )

        total_cases = len(cases)
        accuracy_rate = (
            round(passed_cases / total_cases * 100, 2) if total_cases else 0.0
        )
        average_runtime = (
            round(total_runtime_ms / executed_cases, 3) if executed_cases else 0.0
        )
        regressions = total_cases - passed_cases

        for stats in category_stats.values():
            count = stats["total"]
            stats["accuracy"] = round(stats["passed"] / count * 100, 2)
            stats["avg_ms"] = round(stats["time_ms"] / count, 3)

        violations: List[str] = []
        accuracy_target = float(targets.get("target_accuracy_rate", 100.0))
        max_runtime = float(targets.get("max_avg_runtime_ms", 5.0))
        max_regressions = int(targets.get("max_regressions", 0))

        if accuracy_rate < accuracy_target:
            violations.append(
                f"Accuracy {accuracy_rate}% is below target {accuracy_target}%."
            )
        if average_runtime > max_runtime:
            violations.append(
                f"Average runtime {average_runtime} ms exceeds {max_runtime} ms."
            )
        if regressions > max_regressions:
            violations.append(
                f"Regression count {regressions} exceeds maximum {max_regressions}."
            )
        if executed_cases != total_cases:
            violations.append(
                f"Only {executed_cases} of {total_cases} benchmark cases executed."
            )

        return BenchmarkReport(
            version=str(manifest.get("version", "unknown")),
            total_cases=total_cases,
            passed_cases=passed_cases,
            accuracy_rate=accuracy_rate,
            avg_runtime_ms=average_runtime,
            regression_count=regressions,
            sla_passed=not violations,
            sla_violations=violations,
            results=results,
            category_summaries=category_stats,
        )
