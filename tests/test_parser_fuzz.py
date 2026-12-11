import random
import string

from cifi.parser import (
    CargoParser,
    GenericParser,
    GitHubActionsParser,
    JestParser,
    PytestParser,
)


def test_parsers_handle_seeded_adversarial_text_without_unbounded_diagnostics():
    rng = random.Random(20261211)
    alphabet = string.ascii_letters + string.digits + string.punctuation + " \t\n" + chr(27) + chr(7)
    parser_types = [
        CargoParser,
        GenericParser,
        GitHubActionsParser,
        JestParser,
        PytestParser,
    ]

    for _ in range(120):
        line_count = rng.randint(1, 40)
        lines = [
            "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 180)))
            for _ in range(line_count)
        ]
        parser_input = "\n".join(lines)
        for parser_type in parser_types:
            parser = parser_type(max_diagnostics=12, max_field_chars=300)
            report = parser.parse(parser_input, source_name="fuzz.log")
            assert len(report.diagnostics) <= 12
            assert report.total_lines_parsed == line_count
            for diagnostic in report.diagnostics:
                assert len(diagnostic.summary) <= 2048
                assert len(diagnostic.message) <= 300
                if diagnostic.context:
                    assert len(diagnostic.context.raw_lines) <= 11
                    assert all(len(line) <= 1024 for line in diagnostic.context.raw_lines)
