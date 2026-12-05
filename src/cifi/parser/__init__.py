from typing import Dict, Type

from cifi.parser.base import BaseParser
from cifi.parser.cargo_parser import CargoParser
from cifi.parser.generic_parser import GenericParser
from cifi.parser.github_actions import GitHubActionsParser
from cifi.parser.jest_parser import JestParser
from cifi.parser.pytest_parser import PytestParser

PARSER_REGISTRY: Dict[str, Type[BaseParser]] = {
    "github_actions": GitHubActionsParser,
    "pytest": PytestParser,
    "jest": JestParser,
    "cargo": CargoParser,
    "generic": GenericParser,
}


def get_parser(name_or_content: str, auto_detect: bool = True) -> BaseParser:
    """Retrieve a parser by explicit name or detect one from log content."""
    parser_name = name_or_content.strip().lower()
    if parser_name in PARSER_REGISTRY:
        return PARSER_REGISTRY[parser_name]()

    if auto_detect:
        text = name_or_content.lower()
        if "##[error]" in text or "##[warning]" in text:
            return GitHubActionsParser()
        if "failed " in text and "::" in text:
            return PytestParser()
        if "fail " in text and (
            ".test." in text
            or ".spec." in text
            or "test suites:" in text
            or "npm err!" in text
        ):
            return JestParser()
        if re_cargo_error(text):
            return CargoParser()

    return GenericParser()


def re_cargo_error(text: str) -> bool:
    """Return whether a log contains a Rust compiler diagnostic and source span."""
    return "error[e" in text and "-->" in text
