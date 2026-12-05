from cifi.benchmarks import BenchmarkReport, BenchmarkRunner


def test_benchmark_release_gate():
    report = BenchmarkRunner().run()
    assert isinstance(report, BenchmarkReport)
    assert report.total_cases == 17
    assert report.passed_cases == 17, report.results
    assert report.regression_count == 0
    assert report.accuracy_rate == 100.0
    assert report.sla_passed is True
    assert report.sla_violations == []
