import random
import string

from cifi.models import DiagnosticItem
from cifi.rules import RuleEngine


def test_builtin_regex_rules_handle_seeded_adversarial_text():
    rng = random.Random(20261211)
    alphabet = string.ascii_letters + string.digits + string.punctuation + " \\t"
    candidates = [
        "x" * 16000,
        "error[" + ("E" * 8000),
        "relation " + ("name " * 2500) + " does not exist",
        "peer dep" + (" " * 8000) + "conflict",
        "expected " + ("nested_" * 1500) + " actual",
    ]
    for _ in range(80):
        candidates.append(
            "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 4096)))
        )

    engine = RuleEngine()
    for candidate in candidates:
        diagnostic = DiagnosticItem(
            summary=candidate[:4096],
            message=candidate[-4096:],
        )
        for rule in engine.rules:
            rule.evaluate(diagnostic)
