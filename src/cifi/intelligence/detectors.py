import re
from typing import Tuple

from cifi.models import Framework, Language


class EnvironmentDetector:
    """Detect the primary language ecosystem and likely framework from log text."""

    PYTHON_KEYWORDS = re.compile(
        r"(\.py[:\s]|Traceback \(most recent call last\):|ModuleNotFoundError|ImportError|pytest|pyproject\.toml|uv\.lock|requirements\.txt|pip|poetry)",
        re.IGNORECASE,
    )
    NODE_KEYWORDS = re.compile(
        r"(\.(?:js|ts|jsx|tsx)[:\s]|npm ERR!|node_modules|FAIL src/|Jest|yarn\.lock|pnpm-lock\.yaml|package\.json)",
        re.IGNORECASE,
    )

    @classmethod
    def detect(cls, log_content: str) -> Tuple[Language, Framework]:
        """Detect ecosystem and framework case-insensitively."""
        text = log_content.lower()
        python_matches = len(cls.PYTHON_KEYWORDS.findall(log_content))
        node_matches = len(cls.NODE_KEYWORDS.findall(log_content))

        language = Language.GENERIC
        if python_matches > node_matches and python_matches > 0:
            language = Language.PYTHON
        elif node_matches > python_matches and node_matches > 0:
            language = Language.NODE

        framework = Framework.GENERIC
        if language == Language.PYTHON:
            if "uv" in text or "uv.lock" in text:
                framework = Framework.UV
            elif "poetry" in text or "poetry.lock" in text:
                framework = Framework.POETRY
            elif "pytest" in text or "failed " in text:
                framework = Framework.PYTEST
            elif "pip" in text or "requirements.txt" in text:
                framework = Framework.PIP
        elif language == Language.NODE:
            if "jest" in text or "fail " in text:
                framework = Framework.JEST
            elif "npm" in text or "package.json" in text:
                framework = Framework.NPM

        return language, framework
