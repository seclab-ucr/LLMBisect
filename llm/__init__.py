"""
LLM interface module for vulnerability analysis.
"""
from .client import LLMClient
from .prompts import PromptBuilder
from .analyzers import (
    determine_if_commit_introduces_vulnerability,
    determine_which_commit_introduces_vulnerability,
    identify_critical_lines,
)

__all__ = [
    "LLMClient",
    "PromptBuilder",
    "determine_if_commit_introduces_vulnerability",
    "determine_which_commit_introduces_vulnerability",
    "identify_critical_lines",
]
